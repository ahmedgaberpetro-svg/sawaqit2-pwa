
import time, math, random
import streamlit as st

# ============ إعداد الصفحة وملفات PWA ============
st.set_page_config(page_title="موزّع السواقط (ويب)", page_icon="icon-192.png", layout="wide")

st.markdown(
    """
    <link rel="manifest" href="manifest.webmanifest" />
    <link rel="apple-touch-icon" href="apple-touch-icon.png" />
    <meta name="theme-color" content="#0ea5e9" />
    """,
    unsafe_allow_html=True,
)

# ============ دوال حساب التكلفة والتوزيع ============

STEP_UNITS = 10  # 1 m3 = 10 steps of 0.1
TOL_MILLS = 1    # 1 milli = 0.001 جنيه

def tier_mapping(p1: float):
    """تعيين أسعار الشرائح 2 و3 بناءً على الشريحة 1."""
    p1r = round(float(p1), 2)
    if p1r == 2.35: return 3.10, 3.60
    if p1r == 2.50: return 3.25, 3.75
    if p1r == 2.60: return 3.35, 4.00
    if p1r == 3.00: return 4.00, 5.00
    if p1r == 4.00: return 5.00, 7.00
    # افتراضي: استخدم ما أدخله المستخدم لاحقًا
    return None, None

def price_mills(q, p1, p2, p3, fee, stamp):
    """تكلفة شهر بالملّي (جنيه * 1000)."""
    t1, t2, t3 = p1 + stamp, p2 + stamp, p3 + stamp
    if q <= 30:
        v = q * t1
    elif q <= 60:
        v = 30 * t1 + (q - 30) * t2
    else:
        v = 30 * t1 + 30 * t2 + (q - 60) * t3
    v += fee
    return int(round(v * 1000, 0))

def build_price_tbl(Umax, p1, p2, p3, fee, stamp):
    """جدول تكلفة لكل 0.1 م3 (وحدات) حتى Umax."""
    tbl = [0] * (Umax + 1)
    for u in range(Umax + 1):
        q = u / STEP_UNITS
        tbl[u] = price_mills(q, p1, p2, p3, fee, stamp)
    return tbl

def to_units(q):
    return int(round(q * STEP_UNITS))

def from_units(u):
    return u / STEP_UNITS

def random_start(totalU, months, zero_idx):
    """تقسيم أولي عشوائي للوحدات مع تثبيت الشهور صفر استهلاك."""
    qU = [0] * months
    free = [i for i in range(months) if i not in zero_idx]
    freeU = totalU
    if not free:
        return qU
    # أوزان عشوائية
    import math, random
    ws = [random.random() + 0.01 for _ in free]
    s = sum(ws)
    base = []
    frac = []
    used = 0
    for w in ws:
        t = (w / s) * freeU
        b = int(math.floor(t))
        base.append(b)
        frac.append(t - b)
        used += b
    need = freeU - used
    # وزّع المتبقي على أكبر الكسور
    for _ in range(need):
        j = max(range(len(frac)), key=lambda k: frac[k])
        base[j] += 1
        frac[j] = -1
    for k, i in enumerate(free):
        qU[i] = base[k]
    return qU

def apply_move(qU, vM, i, j, priceTbl):
    qU[i] += 1; vM[i] = priceTbl[qU[i]]
    qU[j] -= 1; vM[j] = priceTbl[qU[j]]

def sumL(a):
    return sum(a)

def exact_finish(qU, vM, months, targetM, priceTbl, Umax, zero_idx, iters=4):
    """قفل الفارق بخطوة أو اثنتين إن أمكن."""
    zeros = set(zero_idx)
    for _ in range(iters):
        cur = sumL(vM)
        need = targetM - cur
        if abs(need) <= TOL_MILLS:
            return
        pairs = []
        for i in range(months):
            if i in zeros: continue
            if qU[i] < Umax:
                for j in range(months):
                    if i == j or j in zeros: continue
                    if qU[j] > 0:
                        di = priceTbl[qU[i]+1] - vM[i] - (vM[j] - priceTbl[qU[j]-1])
                        pairs.append((di, i, j))
        if not pairs:
            return
        # هل توجد نقلة تساوي المطلوب بالضبط؟
        for di, i, j in pairs:
            if di == need:
                apply_move(qU, vM, i, j, priceTbl)
                return
        # خطوة أقرب ما يكون
        di, i, j = min(pairs, key=lambda x: abs(need - x[0]))
        apply_move(qU, vM, i, j, priceTbl)

def solve(total_q, target_v, months, p1, p2, p3, fee, stamp, zero_months,
          slow=False, seed=None):
    """محرّك البحث: Hill-Climb + Restarts + Finish دقيق."""
    if seed is not None:
        random.seed(seed)
    totalU = to_units(total_q)
    targetM = int(round(target_v * 1000, 0))
    months = int(max(1, min(12, months)))
    zero_idx = [m-1 for m in zero_months if 1 <= m <= months]

    Umax = max(totalU, 1200)
    priceTbl = build_price_tbl(Umax, p1, p2, p3, fee, stamp)

    MAX_RESTARTS = 600 if slow else 120
    TIME_BUDGET   = 2.5 if slow else 0.25

    bestQ = None
    bestV = None
    bestDiff = 10**18

    for _ in range(MAX_RESTARTS):
        qU = random_start(totalU, months, zero_idx)
        vM = [priceTbl[q] for q in qU]
        t0 = time.time()

        while time.time() - t0 < TIME_BUDGET:
            cur = sumL(vM)
            diff = abs(cur - targetM)
            if diff < bestDiff:
                bestDiff = diff
                bestQ, bestV = qU[:], vM[:]
                if bestDiff <= TOL_MILLS:
                    break

            needUp = cur < targetM
            gain = [-(10**18)] * months
            loss = [+(10**18)] * months
            for i in range(months):
                if i in zero_idx:
                    continue
                if qU[i] < Umax: gain[i] = priceTbl[qU[i]+1] - vM[i]
                if qU[i] > 0:    loss[i] = vM[i] - priceTbl[qU[i]-1]

            moved = False
            if needUp:
                bestNet = -(10**18); iBest = jBest = None
                for i in range(months):
                    if i in zero_idx or gain[i] <= -10**17: continue
                    for j in range(months):
                        if j == i or j in zero_idx or loss[j] >= 10**17: continue
                        net = gain[i] - loss[j]
                        if net > bestNet:
                            bestNet, iBest, jBest = net, i, j
                if iBest is not None:
                    apply_move(qU, vM, iBest, jBest, priceTbl)
                    moved = True
            else:
                bestNet = +(10**18); iBest = jBest = None
                for i in range(months):
                    if i in zero_idx or gain[i] <= -10**17: continue
                    for j in range(months):
                        if j == i or j in zero_idx or loss[j] >= 10**17: continue
                        net = gain[i] - loss[j]
                        if net < bestNet:
                            bestNet, iBest, jBest = net, i, j
                if iBest is not None:
                    apply_move(qU, vM, iBest, jBest, priceTbl)
                    moved = True

            if not moved:
                break

        # إنهاء دقيق
        exact_finish(qU, vM, months, targetM, priceTbl, Umax, zero_idx)

        cur2 = sumL(vM)
        if abs(cur2 - targetM) < bestDiff:
            bestDiff = abs(cur2 - targetM)
            bestQ, bestV = qU[:], vM[:]
            if bestDiff <= TOL_MILLS:
                break

    # نتائج شهرية
    rows = []
    totQ = 0.0
    totV = 0.0
    for m in range(months):
        q = from_units(bestQ[m])
        v = bestV[m] / 1000.0
        rows.append((m+1, q, v))
        totQ += q
        totV += v

    return rows, totQ, totV, bestDiff/1000.0

# ============ واجهة المستخدم ============

st.title("💧 موزّع السواقط (نسخة ويب)")

with st.sidebar:
    st.header("المعطيات")
    total_q = st.number_input("إجمالي الكمية (م³)", min_value=0.0, value=392.9, step=0.1)
    target_v = st.number_input("القيمة المطلوبة (جنيه)", min_value=0.0, value=1533.145, step=0.001)
    months = st.number_input("عدد الشهور", min_value=1, max_value=12, value=8, step=1)

    st.markdown("---")
    p1_option = st.selectbox("سعر الشريحة 1", [2.35, 2.5, 2.6, 3.0, 4.0], index=3)
    mapped = tier_mapping(p1_option)
    if mapped[0] is None:
        p2 = st.number_input("سعر الشريحة 2", min_value=0.0, value=4.0, step=0.001)
        p3 = st.number_input("سعر الشريحة 3", min_value=0.0, value=5.0, step=0.001)
    else:
        p2, p3 = mapped
        st.write(f"**سعر الشريحة 2**: {p2} – **سعر الشريحة 3**: {p3}")

    fee = st.number_input("Monthly Fee (الرسم الشهري)", min_value=0.0, value=17.5, step=0.1)
    stamp = 0.036
    st.caption("دمغة الاستهلاك ثابتة: 0.036")

    zero_months = st.multiselect("شهور بلا استهلاك", list(range(1, int(months)+1)), default=[])
    slow = st.toggle("أقصى الدقة (أبطأ)", value=False)
    if "seed" not in st.session_state:
        st.session_state.seed = None

col1, col2 = st.columns([1,1])
do_calc = col1.button("احسب", use_container_width=True)
do_try  = col2.button("جرّب احتمال جديد", use_container_width=True)

if do_try:
    st.session_state.seed = random.randint(0, 10**9)
elif do_calc and st.session_state.get("seed") is None:
    # لا شيء: استخدم بذرة None
    pass

if do_calc or do_try:
    rows, totQ, totV, diff = solve(
        total_q=total_q,
        target_v=target_v,
        months=months,
        p1=p1_option, p2=p2, p3=p3, fee=fee, stamp=stamp,
        zero_months=zero_months,
        slow=slow,
        seed=st.session_state.seed,
    )

    st.subheader("النتيجة")
    import pandas as pd
    df = pd.DataFrame(rows, columns=["Month", "Quantity", "Value"])
    df["Quantity"] = df["Quantity"].map(lambda x: round(x, 1))
    df["Value"] = df["Value"].map(lambda x: round(x, 3))
    st.dataframe(df, use_container_width=True, hide_index=True)
    st.write(f"**Totals** → الكمية: `{totQ:.1f}` م³ — القيمة: `{totV:.3f}` جنيه")
    if diff <= 0.001:
        st.success("تطابق 100% تقريبًا ✨ (≤ 0.001 جنيه)")
    else:
        st.info(f"أقرب نتيجة: فرق = `{diff:.3f}` جنيه.")

else:
    st.info("ادخل القيم من الشريط الجانبي ثم اضغط **احسب**.")
