"""Composants Streamlit : page Connexion et selection projet."""
from __future__ import annotations

from typing import Literal, cast

import streamlit as st

from api.client import SysonClient
from api.errors import SysonError
from config.settings import Settings
from ui.state import invalidate_indexes


def connection_form(defaults: Settings) -> SysonClient | None:
    st.subheader("Connexion a SysON")
    with st.form("connexion"):
        url = st.text_input("URL de l'instance", defaults.base_url)
        mode = st.selectbox("Authentification", ["none", "bearer", "basic"],
                            index=["none", "bearer", "basic"].index(defaults.auth_mode))
        token = st.text_input("Token (bearer)", defaults.token or "", type="password")
        c1, c2 = st.columns(2)
        user = c1.text_input("Utilisateur (basic)", defaults.username or "")
        pwd = c2.text_input("Mot de passe (basic)", defaults.password or "", type="password")
        timeout = st.number_input("Timeout (s)", 1.0, 120.0, float(defaults.timeout))
        verify = st.checkbox("Verifier le certificat SSL", defaults.verify_ssl)
        with st.expander("Options reseau"):
            o1, o2 = st.columns(2)
            retries = int(o1.number_input("Nouvelles tentatives (erreurs transitoires)", 0, 10,
                                          int(defaults.retries)))
            bulk = o2.number_input("Delai de chargement du modele (s)", 10.0, 1800.0,
                                   float(defaults.bulk_timeout))
        submitted = st.form_submit_button("Se connecter")
    if not submitted:
        return st.session_state.get("client")
    settings = Settings(base_url=url, auth_mode=cast(Literal["none", "bearer", "basic"], mode), token=token or None,
                        username=user or None, password=pwd or None,
                        timeout=timeout, verify_ssl=verify, page_size=defaults.page_size,
                        retries=retries, bulk_timeout=bulk, backoff=defaults.backoff,
                        cache_ttl=defaults.cache_ttl)
    client = SysonClient(settings)
    try:
        n = client.check_availability()
    except SysonError as e:
        st.session_state.pop("client", None)
        st.error(f"Connexion impossible : {e}")
        return None
    invalidate_indexes()          # donnees d'une autre instance = obsoletes
    st.session_state.pop("remote_client", None)
    st.session_state["client"] = client
    st.success(f"Connecte. {n} projet(s) disponible(s).")
    return client
