import xml.etree.ElementTree as ET
from urllib.parse import quote
import streamlit as st
import requests
from coin_checker import DEX, CHAINS, get, market, security, analyze

st.set_page_config(page_title="فاحص العملات", page_icon="🔍")
st.markdown("<style>.stApp{direction:rtl;text-align:right}</style>", unsafe_allow_html=True)
st.title("🔍 فاحص العملات الجديدة")
st.caption("أداة لكشف المخاطر، وليست توصية بالشراء.")


@st.cache_data(ttl=600)
def news(name, symbol):
    query = quote(f'"{name}" {symbol} crypto')
    r = requests.get(f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en", timeout=20)
    r.raise_for_status()
    return [(i.findtext("title", ""), i.findtext("link", "")) for i in ET.fromstring(r.content).findall(".//item")[:5]]


def details(pair, sec):
    day = (pair.get("txns") or {}).get("h24") or {}
    liq = (pair.get("liquidity") or {}).get("usd")
    vol = (pair.get("volume") or {}).get("h24")
    a, b, c = st.columns(3)
    a.metric("عدد الحاملين", (sec or {}).get("holder_count") or "غير معروف")
    b.metric("عمليات شراء 24س", day.get("buys", "غير معروف"))
    c.metric("عمليات بيع 24س", day.get("sells", "غير معروف"))
    d, e = st.columns(2)
    d.metric("السيولة $", f"{liq:,.0f}" if liq is not None else "غير معروف")
    e.metric("التداول 24س $", f"{vol:,.0f}" if vol is not None else "غير معروف")
    st.caption("عدد العمليات ليس عدد المشترين: قد يكرر حساب واحد الشراء.")
    with st.expander("📰 الأخبار"):
        token = pair["baseToken"]
        try:
            items = news(token.get("name", ""), token.get("symbol", ""))
        except (requests.RequestException, ET.ParseError):
            st.write("تعذر جلب الأخبار")
            return
        if not items:
            st.write("لا توجد أخبار. هذا شائع للعملات الجديدة.")
        for title, link in items:
            st.text(title)
            if link.startswith("https://news.google.com/"):
                st.link_button("قراءة", link)
        st.caption("قد تخص بعض الأخبار عملة أخرى بنفس الاسم، وقد تكون إعلانات.")


def show(chain, address):
    try:
        pair = market(chain, address)
        if not pair:
            st.error("❌ لا تشترِ: لا توجد بيانات سوق لهذه العملة")
            return
        sec = security(chain, address)
        verdict, reasons = analyze(chain, pair, sec)
    except requests.RequestException:
        st.warning("تعذر الفحص الآن. لا تشترِ دون فحص.")
        return
    with st.container(border=True):
        st.text(f"{pair['baseToken'].get('symbol')}  |  {chain}")
        box = st.error if verdict.startswith("❌") else st.warning if verdict.startswith("⚠") else st.info
        box(verdict)
        for reason in reasons:
            st.write("•", reason)
        details(pair, sec)
        url = pair.get("url", "")
        if url.startswith("https://dexscreener.com/"):
            st.link_button("عرض الشارت", url)


latest_tab, one_tab = st.tabs(["أحدث العملات", "فحص عملة"])

with latest_tab:
    if st.button("ابدأ الفحص", type="primary", use_container_width=True):
        try:
            with st.spinner("جارٍ الفحص..."):
                latest = get(f"{DEX}/token-profiles/latest/v1")
                for t in [t for t in latest if t.get("chainId") in CHAINS][:10]:
                    show(t["chainId"], t["tokenAddress"])
        except requests.RequestException:
            st.warning("تعذر جلب القائمة، حاول بعد قليل.")

with one_tab:
    chain = st.selectbox("الشبكة", list(CHAINS))
    address = st.text_input("عنوان العقد").strip()
    if st.button("افحص", use_container_width=True) and address:
        if address.isalnum():
            show(chain, address)
        else:
            st.warning("العنوان غير صحيح")
