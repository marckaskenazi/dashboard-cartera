import streamlit as st
from google.cloud import bigquery
from google.oauth2 import service_account
from google.auth import default
import gspread
import pandas as pd
import base64, os

PROJECT_ID = "meli-bi-data"

_SCOPES = [
    "https://www.googleapis.com/auth/bigquery",
    "https://spreadsheets.google.com/feeds",
    "https://www.googleapis.com/auth/drive",
]

def _get_credentials():
    if "gcp_service_account" in st.secrets:
        return service_account.Credentials.from_service_account_info(
            st.secrets["gcp_service_account"], scopes=_SCOPES
        )
    creds, _ = default(scopes=_SCOPES)
    return creds

st.set_page_config(page_title="Buscador de Cartera | Mercado Ads", layout="wide", page_icon="🛒")

_logo_html = ""
_logo_candidates = [
    "meli_logo.png",
    os.path.expanduser("~/Downloads/logo_meli.png"),
    os.path.expanduser("~/Downloads/meli_logo.png"),
]
for _logo_path in _logo_candidates:
    if os.path.exists(_logo_path):
        with open(_logo_path, "rb") as _f:
            _b64 = base64.b64encode(_f.read()).decode()
        _logo_html = f'<div style="float:right; background:#FFE600; border-radius:50%; width:80px; height:80px; display:flex; align-items:center; justify-content:center; margin-top:-8px;"><img src="data:image/png;base64,{_b64}" style="height:72px; width:72px; border-radius:50%; object-fit:cover;"></div>'
        break

st.markdown(f"""
<style>
  .meli-header {{
      background-color: #FFE600;
      padding: 1.2rem 2rem;
      border-radius: 10px;
      margin-bottom: 1.5rem;
      overflow: hidden;
  }}
  .meli-header h1 {{
      color: #2D3277;
      margin: 0;
      font-size: 1.7rem;
      font-weight: 800;
      letter-spacing: -0.5px;
  }}
  .meli-header p {{
      color: #2D3277;
      margin: 0.3rem 0 0 0;
      font-size: 0.9rem;
      opacity: 0.75;
  }}
  [data-testid="metric-container"] {{
      background-color: #FFFFFF;
      border: 1px solid #E8E8E8;
      border-left: 5px solid #FFE600;
      border-radius: 8px;
      padding: 1rem 1.2rem;
      box-shadow: 0 1px 4px rgba(45,50,119,0.06);
  }}
  [data-testid="stMetricLabel"] > div {{
      color: #2D3277 !important;
      font-weight: 600;
      font-size: 0.8rem;
      text-transform: uppercase;
      letter-spacing: 0.5px;
  }}
  [data-testid="stMetricValue"] > div {{
      color: #2D3277 !important;
      font-size: 1.4rem;
      font-weight: 700;
  }}
  h2, h3 {{ color: #2D3277 !important; }}
  hr {{ border-color: #FFE600 !important; border-width: 2px !important; }}
  label {{ color: #2D3277 !important; font-weight: 600; }}
</style>

<div class="meli-header">
  {_logo_html}
  <h1>Mercado Ads — Buscador de Cartera</h1>
  <p>Ingresá un Customer ID para ver en qué cartera se encuentra y su historial de revenues.</p>
</div>
""", unsafe_allow_html=True)

cust_id_input = st.text_input("Customer ID", placeholder="Ej: 123456789")

QUERY = """
WITH tabla_display AS (
  SELECT DISTINCT
    acc.account_id,
    acc.name,
    adv.advertiser_id
  FROM `meli-bi-data.SBOX_ADVERTISINGDISPLAY.as_account` acc
  LEFT JOIN `meli-bi-data.SBOX_ADVERTISINGDISPLAY.as_advertiser` adv
    ON acc.account_id = adv.account_id
)
SELECT
  a.fecha,
  a.sit_site_id,
  a.cartera,
  a.cus_cust_id,
  a.advertiser_id,
  b.name                    AS name_advertiser,
  c.cus_nickname            AS name_cust_id,
  SUM(TGMV)                                                                             AS TGMV,
  SUM(revenues_lc_siniva_pads)                                                          AS revenues_lc_siniva_pads,
  SUM(revenues_lc_siniva_displaytotal)                                                  AS revenues_lc_siniva_displaytotal,
  SUM(revenues_lc_siniva_bads)                                                          AS revenues_lc_siniva_bads,
  SUM(revenues_lc_siniva_pads + revenues_lc_siniva_displaytotal + revenues_lc_siniva_bads) AS revenues_lc_siniva_total,
  SUM(TGMV_USD)                                                                         AS TGMV_USD,
  SUM(revenues_usd_siniva_pads)                                                         AS revenues_usd_siniva_pads,
  SUM(revenues_usd_siniva_displaytotal)                                                 AS revenues_usd_siniva_displaytotal,
  SUM(revenues_usd_siniva_bads)                                                         AS revenues_usd_siniva_bads,
  SUM(revenues_usd_siniva_pads + revenues_usd_siniva_displaytotal + revenues_usd_siniva_bads) AS revenues_usd_siniva_total
FROM `meli-bi-data.SBOX_MELI_BI_ADS.BIADS_REVENUESTGMV_ADS_SEGMENTO` a
LEFT JOIN tabla_display b ON a.advertiser_id = b.advertiser_id
LEFT JOIN `meli-bi-data.WHOWNER.LK_SEGMENTO_SELLERS` c ON c.CUS_CUST_ID_SEL = a.cus_cust_id
WHERE fecha >= '2023-01-01'
  AND cus_cust_id = @CUSTID
GROUP BY 1,2,3,4,5,6,7
ORDER BY fecha DESC
"""

if "df_result" not in st.session_state:
    st.session_state.df_result = None
    st.session_state.last_cust_id = None

if st.button("Buscar", type="primary") and cust_id_input:
    try:
        cust_id = int(cust_id_input.strip())
    except ValueError:
        st.error("El CUST ID debe ser un número.")
        st.stop()

    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("CUSTID", "INT64", cust_id)]
    )

    with st.spinner("Consultando BigQuery..."):
        try:
            client = bigquery.Client(project=PROJECT_ID, credentials=_get_credentials())
            df_raw = client.query(QUERY, job_config=job_config).to_dataframe()
        except Exception as e:
            st.error(f"Error al conectar con BigQuery: {e}")
            st.stop()

    if df_raw.empty:
        st.warning(f"No se encontraron resultados para el CUST ID **{cust_id}**.")
        st.session_state.df_result = None
    else:
        _num_cols = [
            "TGMV", "TGMV_USD",
            "revenues_lc_siniva_pads", "revenues_lc_siniva_displaytotal",
            "revenues_lc_siniva_bads", "revenues_lc_siniva_total",
            "revenues_usd_siniva_pads", "revenues_usd_siniva_displaytotal",
            "revenues_usd_siniva_bads", "revenues_usd_siniva_total",
        ]
        for col in _num_cols:
            if col in df_raw.columns:
                df_raw[col] = df_raw[col].apply(lambda x: round(float(x), 2) if x is not None else 0)

        df_raw = df_raw.rename(columns={
            "fecha": "Fecha", "sit_site_id": "Site", "cartera": "Cartera",
            "cus_cust_id": "Cust ID", "advertiser_id": "Advertiser ID",
            "name_advertiser": "Advertiser", "name_cust_id": "Nombre",
            "TGMV": "TGMV LC", "revenues_lc_siniva_pads": "PAds LC",
            "revenues_lc_siniva_displaytotal": "Display LC", "revenues_lc_siniva_bads": "BAds LC",
            "revenues_lc_siniva_total": "Total Rev LC", "TGMV_USD": "TGMV USD CC",
            "revenues_usd_siniva_pads": "PAds USD CC", "revenues_usd_siniva_displaytotal": "Display USD CC",
            "revenues_usd_siniva_bads": "BAds USD CC", "revenues_usd_siniva_total": "Total Rev USD CC",
        })
        df_raw["Fecha"]       = pd.to_datetime(df_raw["Fecha"])
        df_raw["Ratio LC"]    = df_raw.apply(lambda r: round(r["Total Rev LC"]     / r["TGMV LC"]     * 100, 2) if r["TGMV LC"]     > 0 else 0, axis=1)
        df_raw["Ratio USD CC"]= df_raw.apply(lambda r: round(r["Total Rev USD CC"] / r["TGMV USD CC"] * 100, 2) if r["TGMV USD CC"] > 0 else 0, axis=1)

        st.session_state.df_result    = df_raw
        st.session_state.last_cust_id = cust_id

if st.session_state.df_result is not None:
    df      = st.session_state.df_result
    cust_id = st.session_state.last_cust_id

    nombre  = df["Nombre"].dropna().iloc[0] if not df["Nombre"].dropna().empty else "—"
    cartera = df["Cartera"].dropna().iloc[0] if not df["Cartera"].dropna().empty else "—"
    site    = df["Site"].dropna().iloc[0]    if not df["Site"].dropna().empty    else "—"

    c1, c2, c3 = st.columns(3)
    c1.metric("Nombre", nombre)
    c2.metric("Cartera", cartera)
    c3.metric("Site", site)

    BASE_COLS = ["Fecha", "Site", "Cartera", "Cust ID", "Advertiser", "Nombre"]
    LC_COLS   = ["TGMV LC",     "PAds LC",     "Display LC",     "BAds LC",     "Total Rev LC",     "Ratio LC"]
    USD_COLS  = ["TGMV USD CC", "PAds USD CC", "Display USD CC", "BAds USD CC", "Total Rev USD CC", "Ratio USD CC"]

    # ── Filtro de fechas ──────────────────────────────────────────
    st.divider()
    f1, f2, f3 = st.columns([2, 2, 3])
    fecha_min = df["Fecha"].min().date()
    fecha_max = df["Fecha"].max().date()
    desde = f1.date_input("Desde", value=fecha_min, min_value=fecha_min, max_value=fecha_max)
    hasta = f2.date_input("Hasta", value=fecha_max, min_value=fecha_min, max_value=fecha_max)
    currency = f3.radio("Moneda", ["LC", "USD CC"], horizontal=True)

    rev_cols = LC_COLS if currency == "LC" else USD_COLS

    mask = (df["Fecha"].dt.date >= desde) & (df["Fecha"].dt.date <= hasta)
    dff  = df[mask].copy()

    # ── Tarjetas de totales del período ──────────────────────────
    totals      = dff[rev_cols[:5]].sum()
    tgmv_total  = totals[rev_cols[0]]
    rev_total   = totals[rev_cols[4]]
    ratio_total = round(rev_total / tgmv_total * 100, 2) if tgmv_total > 0 else 0

    st.subheader("Totales del período")
    t1, t2, t3, t4, t5, t6 = st.columns(6)
    t1.metric(rev_cols[0], f"{totals[rev_cols[0]]:,.0f}")
    t2.metric(rev_cols[1], f"{totals[rev_cols[1]]:,.0f}")
    t3.metric(rev_cols[2], f"{totals[rev_cols[2]]:,.0f}")
    t4.metric(rev_cols[3], f"{totals[rev_cols[3]]:,.0f}")
    t5.metric(rev_cols[4], f"{totals[rev_cols[4]]:,.0f}")
    t6.metric("Ratio Ads/NMV", f"{ratio_total:.2f}%")

    # ── Tabla de detalle ─────────────────────────────────────────
    st.divider()
    st.subheader("Detalle por fecha")
    cols_to_show = BASE_COLS + rev_cols
    st.dataframe(dff[cols_to_show], use_container_width=True, hide_index=True)

    col_csv, col_sheets = st.columns([1, 1])

    csv = dff[cols_to_show].to_csv(index=False).encode("utf-8")
    col_csv.download_button(
        label="Descargar CSV",
        data=csv,
        file_name=f"cartera_cust_{cust_id}.csv",
        mime="text/csv",
    )

    if col_sheets.button("Exportar a Google Sheets"):
        with st.spinner("Creando Google Sheet..."):
            try:
                gc = gspread.authorize(_get_credentials())
                sheet = gc.create(f"Cartera_CUSTID_{cust_id}")
                sheet.share(None, perm_type="anyone", role="writer")
                ws = sheet.get_worksheet(0)
                df_str = dff[cols_to_show].astype(str)
                ws.update([df_str.columns.tolist()] + df_str.values.tolist())
                st.success("Sheet creado exitosamente")
                st.markdown(f"[Abrir Google Sheet]({sheet.url})")
            except Exception as e:
                st.error(f"Error al crear el sheet: {e}")
