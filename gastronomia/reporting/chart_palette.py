"""Shared categorical colors from the rating scatter's Streamlit light theme."""

RATING_PALETTE = [
    "#0068c9", "#83c9ff", "#ff2b2b", "#ffabab", "#29b09d",
    "#7defa1", "#ff8700", "#ffd16a", "#6d3fc0", "#d5dae5",
]
TOPIC_COLORS = [RATING_PALETTE[i] for i in (0, 1, 3, 4, 6, 7, 8, 2)]
POLARITY_COLORS = [RATING_PALETTE[i] for i in (4, 2, 8, 9)]
SENTIMENT_COLORS = [RATING_PALETTE[i] for i in (2, 7, 4)]
