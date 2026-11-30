"""Compatibilite entre versions de Streamlit pour l'affichage des tableaux."""
from __future__ import annotations

import pandas as pd
import streamlit as st


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Evite les colonnes a types mixtes (bool + texte) refusees par Arrow."""
    for col in df.columns:
        if df[col].dtype == object:
            df[col] = df[col].map(lambda v: v if v is None or isinstance(v, str) else str(v))
    return df


def show_df(df: pd.DataFrame, container=None) -> None:
    target = container or st
    df = clean(df)
    try:
        target.dataframe(df, hide_index=True, width="stretch")
    except Exception:  # anciennes versions de Streamlit
        target.dataframe(df, hide_index=True, use_container_width=True)
