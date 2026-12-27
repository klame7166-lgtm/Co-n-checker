import html
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote

import requests
import streamlit as st

from coin_checker import DEX, CHAINS, get, market, security, analyze, num

st.set_page_config(page_title="فاحص العملات", page_icon="🔍", layout="centered")
st.markdown("""
<style>
.stApp{direction:rtl;text-align:right;background:#0b0f17;color:#e8ecf3}
.stApp p,.stApp label,.stApp [data-testid="stMetricValue"]{color:#e8ecf3}
#MainMenu,footer{visibility:hidden}
.block-container{padding-top:3.5rem;max-width:720px}
.hero{background:linear-gradient(135deg,#1d2b50,#0f1626);border:1px solid #273556;
 border-radius:18px;padding:18px;margin-bottom:14px}
.hero b{font-size:1.5rem}.hero div{color:#9fb0cc;font-size:.9rem}
.head{display:flex;align-items:center;gap:10px}
.head img{width:42px;height:42px;border-radius:50%}
.sym{font-size:1.2rem;font-weight:700;direction:ltr;unicode-bidi:isolate}
.sub{color:#8c9ab3;font-size:.8rem}
.badge{display:block;border-radius:10px;padding:8px 12px;margin:10px 0;font-weight:700}
.bad{background:#3b1218;color:#ff8a94}.mid{background:#3a2c0c;color:#ffd166}
.ok{background:#0f2a44;color:#7cc4ff}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:8px}
.cell{background:#141b2b;border-radius:10px;padding:8px;text-align:center}
.cell span{display:block;color:#8c9ab3;font-size:.72rem}
.cell b{direction:ltr;unicode-bidi:isolate;font-size:.95rem}
.stButton button{border-radius:12px;font-weight:700}
</style>
<div class="hero"><b>🔍 فاحص العملات</b>
<div>كشف مخاطر العملات الجديدة. ليس توصية بالشراء.</div></div>
""", unsafe_allow_html=True)


def kind(verdict):
    if verdict.startswith("❌"):
        return "bad"
    return "mid" if verdict.startswith("⚠") else "ok"


def money(value):
    value = num(value)
    if value is None:
        return "—"
    for limit, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"${value / limit:.1f}{suffix}"
    return f"${value:,.0f}"


def age(created):
    created = num(created)
    if created is None:
        return "—"
    hours = (time.time() - created / 1000) / 3600
    return f"{hours:.0f} ساعة" if hours < 48 else f"{hours / 24:.0f} يوم"


def fetch(chain, address):
    """يرجع نتيجة عملة واحدة، أو None إذا تعذر الفحص."""
    try:
        pair = market(chain, address)
        if not pair:
            return None
        sec = security(chain, address)
    except requests.RequestException:
        return None
    verdict, reasons = analyze(chain, pair, sec)
    return {"chain": chain, "address": address, "pair": pair, "sec": sec or {},
            "verdict": verdict, "reasons": reasons}


@st.cache_data(ttl=600)
def news(name, symbol):
    query = quote(f'"{name}" {symbol} crypto')
    r = requests.get(f"https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en", timeout=20)
    r.raise_for_status()
    return [(i.findtext("title", ""), i.findtext("link", "")) for i in ET.fromstring(r.content).findall(".//item")[:5]]


def card(item, where="list"):
    pair, sec, token = item["pair"], item["sec"], item["pair"]["baseToken"]
    day = (pair.get("txns") or {}).get("h24") or {}
    change = num((pair.get("priceChange") or {}).get("h24"))
    image = (pair.get("info") or {}).get("imageUrl") or ""
    esc = lambda v: html.escape(str(v))
    icon = f'<img src="{esc(image)}">' if image.startswith(("https://cdn.dexscreener.com/", "https://dd.dexscreener.com/")) else "🪙"
    cells = [
        ("السعر", f"${pair['priceUsd']}" if pair.get("priceUsd") else "—"),
        ("تغير 24س", f"{change:+.1f}%" if change is not None else "—"),
        ("العمر", age(pair.get("pairCreatedAt"))),
        ("السيولة", money((pair.get("liquidity") or {}).get("usd"))),
        ("التداول 24س", money((pair.get("volume") or {}).get("h24"))),
        ("الحاملون", sec.get("holder_count") or "—"),
        ("عمليات شراء", day.get("buys", "—")),
        ("عمليات بيع", day.get("sells", "—")),
        ("القيمة السوقية", money(pair.get("marketCap"))),
    ]
    grid = "".join(f'<div class="cell"><span>{k}</span><b>{esc(v)}</b></div>' for k, v in cells)
    with st.container(border=True):
        st.markdown(
            f'<div class="head">{icon}<div><div class="sym">{esc(token.get("symbol", "?"))}</div>'
            f'<div class="sub">{esc(item["chain"])}</div></div></div>'
            f'<div class="badge {kind(item["verdict"])}">{esc(item["verdict"])}</div>'
            f'<div class="grid">{grid}</div>', unsafe_allow_html=True)
        with st.expander(f"⚠️ أسباب الحكم ({len(item['reasons'])})"):
            for reason in item["reasons"] or ["لم تظهر تحذيرات في الفحص الأولي"]:
                st.write("•", reason)
        with st.expander("📰 الأخبار"):
            if st.toggle("اعرض الأخبار", key=f"news-{where}-{item['chain']}-{item['address']}"):
                try:
                    found = news(token.get("name", ""), token.get("symbol", ""))
                except (requests.RequestException, ET.ParseError):
                    st.write("تعذر جلب الأخبار")
                else:
                    if not found:
                        st.write("لا توجد أخبار. هذا شائع للعملات الجديدة.")
                    for title, link in found:
                        st.text(title)
                        if link.startswith("https://news.google.com/"):
                            st.link_button("قراءة", link)
                    st.caption("قد تخص عملة أخرى بنفس الاسم، وقد تكون إعلانات.")
        st.caption("عنوان العقد")
        st.code(item["address"], language=None)
        url = pair.get("url", "")
        if url.startswith("https://dexscreener.com/"):
            st.link_button("📈 عرض الشارت", url, use_container_width=True)


scan_tab, one_tab, help_tab = st.tabs(["📊 السوق", "🔎 فحص عملة", "📘 الدليل"])

with scan_tab:
    if st.button("🚀 ابدأ الفحص", type="primary", use_container_width=True):
        try:
            latest = get(f"{DEX}/token-profiles/latest/v1")
        except requests.RequestException:
            st.warning("تعذر جلب القائمة، حاول بعد قليل.")
        else:
            tokens = [t for t in latest if t.get("chainId") in CHAINS][:10]
            bar = st.progress(0.0, text="جارٍ الفحص...")
            results = []
            for i, t in enumerate(tokens, 1):
                results.append(fetch(t["chainId"], t["tokenAddress"]))
                bar.progress(i / len(tokens), text=f"فحص {i} من {len(tokens)}")
            bar.empty()
            st.session_state.results = [r for r in results if r]
            st.session_state.failed = sum(r is None for r in results)
            st.session_state.when = time.strftime("%H:%M UTC", time.gmtime())

    results = st.session_state.get("results")
    if results is None:
        st.info("اضغط «ابدأ الفحص» لعرض أحدث العملات.")
    else:
        for col, (label, k) in zip(st.columns(3), [("❌ خطرة", "bad"), ("⚠️ مخاطرة", "mid"), ("🔍 للمراقبة", "ok")]):
            col.metric(label, sum(kind(r["verdict"]) == k for r in results))
        st.caption(f"آخر فحص: {st.session_state.when} — تعذر فحص {st.session_state.failed}")
        choice = st.selectbox("التصفية", ["الكل", "للمراقبة فقط", "إخفاء الخطرة"])
        network = st.selectbox("الشبكة", ["كل الشبكات"] + list(CHAINS))
        shown = [r for r in results
                 if (choice == "الكل" or (choice == "للمراقبة فقط" and kind(r["verdict"]) == "ok")
                     or (choice == "إخفاء الخطرة" and kind(r["verdict"]) != "bad"))
                 and network in ("كل الشبكات", r["chain"])]
        if not shown:
            st.info("لا توجد عملات تطابق التصفية.")
        for item in shown:
            card(item)

with one_tab:
    chain = st.selectbox("شبكة العملة", list(CHAINS))
    address = st.text_input("عنوان العقد").strip()
    if st.button("افحص", use_container_width=True):
        if not address.isalnum():
            st.session_state.pop("single", None)
            st.warning("العنوان غير صحيح")
        else:
            st.session_state.single = fetch(chain, address)
            if not st.session_state.single:
                st.error("❌ لا تشترِ: تعذر الفحص أو لا توجد بيانات")
    single = st.session_state.get("single")
    if single:
        card(single, "single")

with help_tab:
    st.markdown("""
**❌ لا تشترِ:** ظهرت علامة خطر واضحة.

**⚠️ لا أنصح:** تحذيران أو أكثر.

**🔍 للمراقبة:** لم تظهر علامات خطر كبيرة، وهذا لا يعني أنها آمنة.

**قواعد الأمان**
- لا تعطِ أحداً الكلمات السرية لمحفظتك.
- لا تضع مالاً لا تتحمل خسارته.
- جرّب بحساب تجريبي أولاً.
""")
