import os

import httpx
import streamlit as st

BASE = os.environ.get("NETPULSE_API", "http://127.0.0.1:8765")


def call(path, method="GET", *, body=None, params=None, raw=False, timeout=12):
    try:
        with httpx.Client(base_url=BASE, timeout=timeout, trust_env=False) as client:
            res = client.request(method, path, json=body, params=params)
            res.raise_for_status()
            return res.content if raw else res.json()
    except httpx.HTTPStatusError as exc:
        try:
            detail = exc.response.json().get("detail", exc.response.reason_phrase)
        except ValueError:
            detail = exc.response.reason_phrase
        st.error(f"API returned {exc.response.status_code} · {detail}")
    except httpx.RequestError:
        st.error(f"Cannot reach the API at {BASE}. Check that the backend is running.")
    st.stop()
