"""Returns agent: what this deal could pay back. Plain arithmetic, no AI."""


def model(cheque, post_money, years, dilution, exits):
    """exits: {'Bear': value, ...}. Dilution is the total % given up in later rounds."""
    if not (cheque > 0 and post_money >= cheque and 0 < years <= 20 and 0 <= dilution < 100):
        raise ValueError("Check the numbers. The cheque can't exceed the post-money valuation, dilution must be below 100% and years must be between 1 and 20.")
    entry = cheque / post_money
    final = entry * (1 - dilution / 100)
    rows = []
    for name, value in exits.items():
        back = max(value, 0) * final
        multiple = back / cheque
        rows.append({"case": name, "exit": value, "back": back, "multiple": multiple,
                     "irr": (multiple ** (1 / years) - 1) * 100 if multiple > 0 else -100.0})
    return {"entry_stake": entry * 100, "final_stake": final * 100, "years": years, "rows": rows,
            "needed": [(m, cheque * m / final) for m in (3, 10)]}
