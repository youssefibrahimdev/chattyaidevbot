# بوت تليجرام بيرد بذكاء اصطناعي

ملف واحد `bot.py` بيشتغل في وضعين:

- **poll**: تشغيل مباشر على أي جهاز (لابتوب) أو سيرفر شغال على طول.
- **webhook**: على استضافة مجانية زي Render، لأن تليجرام بيبعت الرسايل على رابط HTTPS.

## اللي محتاجينه قبل التشغيل

| الحاجة | مين بيجيبها |
|---|---|
| توكن البوت من @BotFather | يوسف (من حساب تليجرام بتاعه) |
| مفتاح مزود الذكاء الاصطناعي | حساب على المزود (Groq مجانًا) |
| استضافة | Render مجانًا، أو اللابتوب |

## تشغيل على اللابتوب (أسرع طريقة)

```bash
pip install -r requirements.txt
export TELEGRAM_TOKEN="التوكن"
export AI_API_KEY="المفتاح"
python3 bot.py
```

البوت بيقفل على أول شات يبعتله، وأي حد تاني بيترفض.

## تشغيل على Render (24 ساعة)

1. ارفع الملفات على ريبو GitHub.
2. Render → New → Web Service → اربط الريبو.
3. Build: `pip install -r requirements.txt` — Start: `python3 bot.py`
4. Environment:
   - `MODE=webhook`
   - `TELEGRAM_TOKEN` و `AI_API_KEY`
   - `WEBHOOK_SECRET` أي كلمة سر طويلة
   - `WEBHOOK_URL=https://اسم-الخدمة.onrender.com/webhook/<نفس الكلمة>`
5. Render بيحدد `PORT` لوحده، الكود بيقراه.

ملاحظات Render المجاني: الخدمة بتنام بعد 15 دقيقة سكون (أول رسالة بعد النوم بتاخد حوالي دقيقة)، والذاكرة في الرام بتضيع مع كل إعادة تشغيل، والحد 750 ساعة في الشهر للـ workspace كله.

## متغيرات البيئة كلها

| المتغير | افتراضي | الوظيفة |
|---|---|---|
| `TELEGRAM_TOKEN` | — | إلزامي |
| `AI_API_KEY` | — | إلزامي |
| `AI_BASE_URL` | `https://api.groq.com/openai/v1` | عنوان المزود |
| `AI_MODEL` | `openai/gpt-oss-20b` | الموديل |
| `MODE` | `poll` | `poll` أو `webhook` |
| `PORT` | `8080` | بورت الويبهوك |
| `WEBHOOK_SECRET` | عشوائي | حماية مسار الويبهوك |
| `WEBHOOK_URL` | — | تسجيل الويبهوك تلقائي |
| `OWNER_CHAT_ID` | أول شات | تقفيل البوت على صاحبه |
| `HISTORY_TURNS` | `12` | عدد الرسايل اللي بيفتكرها |
| `MAX_REPLY_TOKENS` | `700` | أقصى طول للرد |

## أوامر البوت

- `/start` أو `/help` رسالة ترحيب
- `/reset` مسح ذاكرة المحادثة
- `/id` معرف الشات

## لو حبيت تغيّر المزود

الكود بيتكلم OpenAI-compatible، فالتغيير متغيرين بس:

- Gemini: `AI_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai` و `AI_MODEL=gemini-3.8-flash`
- OpenRouter: `AI_BASE_URL=https://openrouter.ai/api/v1` و `AI_MODEL=` أي موديل مجاني

## حدود معروفة

- الذاكرة قصيرة (آخر رسايل الشات) وبتضيع لو العملية اتعملت لها restart.
- مش بيقرا صوت ولا صور.
- رد واحد لكل رسالة، من غير أدوات ولا بحث على النت.
