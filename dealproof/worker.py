"""Takes deals off the queue. Run as many of these as you like, on as many machines."""
import logging
import threading
import time

from . import config, digest, founders, llm, pipeline, scout, store
from .ingest import Unreadable

log = logging.getLogger("dealproof")
alive = {}  # worker name: when it last went round, for the health page


def work_once(name, model):
    job = store.claim_job(name)
    if not job:
        return False
    try:
        report = pipeline.run(job["name"], job["files"], job["lookups"], model, lambda s: store.beat(job["id"], name, s))
        store.finish(job["id"], name, report)
        store.link_deal(job["id"], report)
    except Unreadable as exc:
        store.fail(job["id"], name, str(exc))
    except llm.LLMError as exc:
        store.fail(job["id"], name, f"The AI model didn't answer ({exc}). Check the model settings, then run this deal again.")
    except Exception:
        log.exception("deal %s failed", job["id"])  # no deck contents in the log
        store.fail(job["id"], name, "Something went wrong while checking this deal. Run it again, and check the server log if it repeats.")
    return True


def loop(model, stop):
    name, next_scout = store.worker_name(), 0.0
    while not stop.is_set():
        alive[name] = time.monotonic()
        try:
            busy = work_once(name, model)
        except Exception:
            log.exception("queue problem")
            busy = False
        if not busy and time.monotonic() > next_scout:  # deals always come first
            next_scout = time.monotonic() + max(60, config.IDLE_SECONDS)
            try:
                scout.run_due(model)
                store.purge_founder_checks(founders.KEEP_DAYS)
                digest.run_due(model)
            except Exception:
                log.exception("scout problem")
        if not busy and not stop.is_set():  # a new deal on this machine wakes the worker at once
            store.work_waiting.wait(min(config.IDLE_SECONDS, max(next_scout - time.monotonic(), 1.0)))
            store.work_waiting.clear()


def start(count, stop=None):
    stop, model = stop or threading.Event(), llm.from_env()
    threads = [threading.Thread(target=loop, args=(model, stop), daemon=True) for _ in range(count)]
    for t in threads:
        t.start()
    return stop, threads


def main():
    logging.basicConfig(level=logging.INFO)
    store.setup()
    _, threads = start(max(config.WORKERS, 1))
    log.info("%d worker(s) running", len(threads))
    try:
        while True:
            time.sleep(60)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
