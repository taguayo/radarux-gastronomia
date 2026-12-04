import pandas as pd


def parse_ratings(value: object) -> list[float]:
    if value is None or pd.isna(value):
        return []
    ratings: list[float] = []
    for item in str(value).split("|"):
        try:
            rating = float(item.strip())
        except ValueError:
            continue
        if 1.0 <= rating <= 5.0:
            ratings.append(rating)
    return ratings
