// Reload while deals are being checked, but never while someone is filling in the form.
setTimeout(function check() {
  const busy = [...document.querySelectorAll("input:not([type=search]), textarea")].some(e => e.type === "file" ? e.files.length : e.value !== e.defaultValue);
  if (busy) setTimeout(check, 4000); else location.reload();
}, 4000);
