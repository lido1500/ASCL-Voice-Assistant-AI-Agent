<div dir="rtl">

# روبوت مساعد معمل ASCL — دليل التشغيل السريع

مساعد صوتي بيتكلم عربي وإنجليزي، شغال كله على جهاز NVIDIA Jetson AGX Orin من غير إنترنت. بيجاوب الزوار عن المعمل ومشاريعه وفريقه، وبيراجع كل إجابة قبل ما يقولها عشان مايألفش معلومات.

الدليل الكامل بالتفصيل في الملف [`docs/manuals/ASCL_Robot_Guide_AR_Egyptian.docx`](../manuals/ASCL_Robot_Guide_AR_Egyptian.docx).

## الكود فين على الجهاز؟

</div>

```
/home/walidel-shafai/Downloads/ascl-voice-agent
```

<div dir="rtl">

## التشغيل

1. اتأكد إن مفيش نسخة تانية شغالة (لو فيه هيطلعلك `address already in use`):

</div>

```bash
ss -ltnp | grep ':8080'
pkill -INT -f 'python -m ascl.main'      # لو فيه نسخة شغالة بإيدك
sudo systemctl stop ascl-voice-agent     # لو شغالة كخدمة
```

<div dir="rtl">

2. شغّل الروبوت، واستنى لحد ما يظهر سطر `startup_complete --- agent is ready` (حوالي 20 ثانية):

</div>

```bash
cd ~/Downloads/ascl-voice-agent
./run_ascl.sh
```

<div dir="rtl">

3. افتح الواجهة في المتصفح على العنوان ده:

</div>

```
http://localhost:8080/kiosk/
```

<div dir="rtl">

4. عشان تقفله: دوس **Ctrl+C** في نفس الـ Terminal.

**مهم:** شغّل دايماً بـ `./run_ascl.sh` مش بـ `python -m ascl.main`، عشان ملف الإعدادات `.env` يتقري.

## وضعين للتشغيل

الروبوت عنده مايك واحد بس، فلازم تختار وضع واحد:

| الوضع | الإعداد في `.env` | الزائر بيعمل إيه |
|---|---|---|
| الشاشة (Kiosk) — الافتراضي | `ENABLE_VOICE_LOOP=false` | بيكتب أو بيدوس على المايك في الواجهة |
| صوت الروبوت | `ENABLE_VOICE_LOOP=true` | بيكلم الروبوت على طول؛ بعد 3 مرات مايفهمش بيطلب منك تكتب |

</div>

```bash
sed -i 's/^ENABLE_VOICE_LOOP=.*/ENABLE_VOICE_LOOP=true/'  .env   # وضع صوت الروبوت
sed -i 's/^ENABLE_VOICE_LOOP=.*/ENABLE_VOICE_LOOP=false/' .env   # وضع الشاشة
```

<div dir="rtl">

وبعد التبديل اقفل الروبوت وشغّله تاني.

## تتأكد إنه شغال صح

</div>

```bash
curl -s http://127.0.0.1:8080/healthz | python3 -m json.tool      # لازم: "status": "ok" و 91 chunk
curl -s http://127.0.0.1:8080/v1/voice/healthz                    # لازم: stt و tts و agent كلهم true
```

<div dir="rtl">

## تحفظ المشروع

</div>

```bash
bash ops/ascl_save_final.sh                                     # نسخة سرية كاملة + نسخة نضيفة
bash ops/ascl_save_final.sh --copy-to "/media/$USER/<الفلاشة>"   # وكمان على فلاشة
```

<div dir="rtl">

النسخة اللي اسمها `PRIVATE` فيها كلمة السر، **ماتتبعتش لحد**. أما النسخة اللي اسمها `release` فهي النضيفة اللي ينفع تتشارك.

## لو حصلت مشكلة

| المشكلة | الحل |
|---|---|
| `address already in use` | فيه نسخة شغالة، اقفلها (الخطوة 1) |
| `Ollama unreachable` | `sudo systemctl restart ollama` |
| المراجِع مكتوب فيه `3b` و `0.95` | ملف `.env` ماتقراش، شغّل بـ `./run_ascl.sh` |
| `chunks=0` | `source activate_agent.sh && python -m ascl.rag.ingest --clear` |
| مايك المتصفح بيسجل سكوت | رجّع `ENABLE_VOICE_LOOP=false` |

باقي المشاكل وحلولها في [TROUBLESHOOTING.md](../TROUBLESHOOTING.md).

</div>
