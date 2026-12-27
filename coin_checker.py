# فاحص العملات الجديدة - أداة تصفية مخاطر، وليست توصية شراء
# لا يحتاج محفظة ولا مفتاح خاص. لا تعطِ أي برنامج كلمات محفظتك أبداً.
import time
import requests

DEX = "https://api.dexscreener.com"
GOPLUS = "https://api.gopluslabs.io/api/v1"
CHAINS = {"ethereum": "1", "bsc": "56", "base": "8453", "solana": "solana"}


def get(url):
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    return r.json()


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def market(chain, address):
    pairs = get(f"{DEX}/latest/dex/tokens/{address}").get("pairs") or []
    pairs = [p for p in pairs if p.get("chainId") == chain
             and p.get("baseToken", {}).get("address", "").lower() == address.lower()]
    if not pairs:
        return None
    return max(pairs, key=lambda p: num((p.get("liquidity") or {}).get("usd")) or 0)


def security(chain, address):
    if chain == "solana":
        url = f"{GOPLUS}/solana/token_security?contract_addresses={address}"
    else:
        url = f"{GOPLUS}/token_security/{CHAINS[chain]}?contract_addresses={address}"
    result = get(url).get("result") or {}
    for key, value in result.items():
        if key.lower() == address.lower():
            return value
    return None


def analyze(chain, pair, sec):
    danger, warn = [], []

    liq = num((pair.get("liquidity") or {}).get("usd"))
    vol = num((pair.get("volume") or {}).get("h24"))
    created = num(pair.get("pairCreatedAt"))
    change = num((pair.get("priceChange") or {}).get("h1"))
    sells = num(((pair.get("txns") or {}).get("h24") or {}).get("sells"))

    if liq is None or liq < 20000:
        danger.append("السيولة ضعيفة أو غير معروفة (أقل من 20 ألف دولار)")
    elif liq < 100000:
        warn.append("السيولة متوسطة")
    if vol is None or vol < 10000:
        warn.append("حجم التداول ضعيف")
    if created is None or (time.time() * 1000 - created) < 24 * 3600 * 1000:
        warn.append("عمرها أقل من يوم أو غير معروف")
    if change is not None and abs(change) > 50:
        warn.append("تحرك سعري عنيف خلال ساعة")
    if not sells:
        danger.append("لا توجد عمليات بيع مسجلة")

    if not sec:
        danger.append("تعذر فحص العقد، اعتبرها غير آمنة")
    elif chain == "solana":
        for field, message in [("mintable", "يمكن إصدار عملات جديدة"),
                               ("freezable", "يمكن تجميد محفظتك")]:
            status = (sec.get(field) or {}).get("status")
            if status == "1":
                danger.append(message)
            elif status != "0":
                danger.append(f"معلومة ناقصة: {message}؟")
        warn.append("فحص Solana هنا أبسط: لا يشمل ضرائب التحويل وكل القيود")
    else:
        if sec.get("is_honeypot") == "1":
            danger.append("فخ: لا يمكن بيعها (Honeypot)")
        elif sec.get("is_honeypot") != "0":
            danger.append("لم يتأكد إمكان البيع")
        if sec.get("is_open_source") != "1":
            danger.append("كود العقد غير منشور")
        for field, message in [("cannot_sell_all", "لا يمكنك بيع كل الكمية"),
                               ("owner_change_balance", "المالك يستطيع تغيير رصيدك")]:
            if sec.get(field) == "1":
                danger.append(message)
        for field, message in [("is_mintable", "يمكن إصدار عملات جديدة"),
                               ("transfer_pausable", "يمكن إيقاف التحويل")]:
            if sec.get(field) == "1":
                warn.append(message)
        for field, name in [("buy_tax", "الشراء"), ("sell_tax", "البيع")]:
            tax = num(sec.get(field))
            if tax is None:
                warn.append(f"ضريبة {name} غير معروفة")
            elif tax > 0.10:
                danger.append(f"ضريبة {name} عالية: {tax:.0%}")

    holders = (sec or {}).get("holders") or []
    if not holders:
        warn.append("توزيع الملاك غير معروف")
    else:
        # قد تشمل النسبة حسابات مجمع السيولة، لذلك هي تحذير فقط
        top = sum(num(h.get("percent")) or 0 for h in holders[:10])
        if top > 0.5:
            warn.append(f"أكبر 10 محافظ تملك {top:.0%}")

    if danger:
        verdict = "❌ لا تشترِ"
    elif len(warn) >= 2:
        verdict = "⚠️ لا أنصح: مخاطرة عالية"
    else:
        verdict = "🔍 اجتازت الفحص الأولي: راقبها، وهذا لا يعني أنها آمنة"
    return verdict, danger + warn


def check(chain, address):
    try:
        pair = market(chain, address)
        if not pair:
            print("❌ لا تشترِ: لا توجد بيانات سوق لهذه العملة\n")
            return
        verdict, reasons = analyze(chain, pair, security(chain, address))
    except requests.RequestException as e:
        print("تعذر الفحص الآن (لا تشترِ دون فحص):", e, "\n")
        return
    print(f"{pair['baseToken'].get('symbol')} | {chain} | {address}")
    print(verdict)
    for r in reasons:
        print(" -", r)
    print(pair.get("url", ""), "\n")


def main():
    print("1) فحص أحدث العملات\n2) فحص عملة بعنوان العقد")
    if input("اختيارك: ").strip() == "2":
        chain = input("الشبكة (ethereum/bsc/base/solana): ").strip().lower()
        if chain not in CHAINS:
            print("شبكة غير مدعومة")
            return
        check(chain, input("عنوان العقد: ").strip())
        return
    try:
        latest = get(f"{DEX}/token-profiles/latest/v1")
    except requests.RequestException as e:
        print("تعذر جلب القائمة:", e)
        return
    tokens = [t for t in latest if t.get("chainId") in CHAINS][:10]
    for t in tokens:
        check(t["chainId"], t["tokenAddress"])
        time.sleep(2)  # احترام حدود الخدمة المجانية


if __name__ == "__main__":
    main()
