def csv_safe_row(row):
    """
    Quote-prefix text cells that a spreadsheet would run as a formula. Members
    can edit some exported text (e.g. their phone number) themselves.
    """
    return [
        f"'{value}" if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value
        for value in row
    ]
