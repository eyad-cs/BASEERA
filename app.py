import base64
from concurrent.futures import ThreadPoolExecutor
import requests
import uvicorn
from fastapi import FastAPI, Form, UploadFile
from fastapi.responses import FileResponse

app = FastAPI()

SEARCH_URL = "https://baseerah.duckdns.org/webhook/parts-search"
API_KEY = "X9p#vL2$mPq7!kR4"
CHAT_URL = "https://dilute-uncheck-eastward.ngrok-free.dev/extract"
ANALYSIS_URL = "https://yolo-api.duckdns.org/analyze-damage"


SEVERITY_URL = "http://84.13.151.83:8000/severity"

cars = {
    "Toyota": {"Camry": "كامري", "Corolla": "كورولا", "Yaris": "يارس"},
    "Hyundai": {"Elantra": "إلنترا", "Sonata": "سوناتا", "Accent": "أكسنت"},
    "Kia": {"Pegas": "بيجاس", "Sportage": "سبورتاج", "K5": "كي 5"},
    "Nissan": {"Sunny": "صني", "Patrol": "باترول", "X-Trail": "إكس تريل"},
    "Ford": {"Taurus": "توروس", "Territory": "تيريتوري", "Explorer": "إكسبلورر"},
    "GMC": {"Yukon": "يوكن", "Sierra": "سييرا", "Acadia": "أكاديا"},
}


# نرسل JSON للخدمة ونرجع ردها
def send(url, data, headers=None):
    try:
        response = requests.post(url, json=data, headers=headers, timeout=90)
        response.raise_for_status()
        return response.json()
    except Exception:
        return {"error": "تعذر الاتصال بالخدمة. جرب مرة ثانية."}


@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/models")
def models(make: str = ""):
    return cars.get(make, {})


@app.post("/analyze")
def analyze(image: UploadFile):
    photo = image.file.read(5 * 1024 * 1024 + 1)
    if not photo:
        return {"error": "اختر صورة أول."}
    if len(photo) > 5 * 1024 * 1024:
        return {"error": "اختر صورة حجمها اقل من 5 MB."}

    data = {"image": base64.b64encode(photo).decode()}
    if not SEVERITY_URL.strip():
        return send(ANALYSIS_URL, data)

    # نرسل الصورة للخدمتين معا، وننتظر الردين قبل إرجاع النتيجة.
    with ThreadPoolExecutor(max_workers=2) as tasks:
        damage_task = tasks.submit(send, ANALYSIS_URL, data)
        severity_task = tasks.submit(send, SEVERITY_URL, data)
        result = damage_task.result()
        severity_result = severity_task.result()

    if not isinstance(result, dict):
        result = {"error": "رد خدمة تحديد الأضرار غير صحيح."}
    if result.get("error"):
        result = {"success": False, "message": result["error"]}

    # الصيغة المقترحة لخدمة الشدة: {"success": true, "severity": "متوسط"}
    result["severity"] = ""
    if isinstance(severity_result, dict):
        level = severity_result.get("severity")
        if not severity_result.get("error") and severity_result.get("success") is not False:
            if isinstance(level, str) and level.strip():
                result["severity"] = level.strip()

    if not result["severity"]:
        result["severityMessage"] = "لم تصل شدة الضرر من الخدمة. تحقق من اتصالها وصيغة ردها."

    return result


@app.post("/search")
def search(
    make: str = Form(),
    model: str = Form(),
    year: int = Form(),
    partName: str = Form(),
):
    data = {
        "make": make,
        "model": model,
        "year": year,
        "vin": "",
        "partName": partName,
        "partType": "any",
    }
    return send(SEARCH_URL, data, {"x-api-key": API_KEY})


@app.post("/chat")
def chat(history: list[str] = Form()):
    message = "هذه المحادثة بالترتيب. أكمل معلومات السيارة والقطع من الرسائل السابقة، واعتمد أحدث تصحيح للمستخدم. أجب عن آخر رسالة فقط.\n\n"
    answer = send(CHAT_URL, {"message": message + "\n".join(history)})

    if answer.get("error"):
        return {"error": answer["error"]}

    result = answer.get("result_from_backend") or {}
    items = result.get("items")
    reply = answer.get("reply") or answer.get("message") or result.get("message")

    if answer.get("status") == "error" or reply == "Error in workflow":
        return {"error": "تعذر إكمال الطلب من خدمة الشات. جرب مرة ثانية."}
    if not items and (result or answer.get("status") == "success"):
        reply = result.get("message") or "لم تصل منتجات لهذا الطلب من خدمة البحث."
    if not reply and not items:
        return {"error": "لم ترسل خدمة الشات ردا."}

    return {"reply": reply or "لقيت لك قطع. تقدر تشوفها أسفل التحليل.", "result": result}


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
