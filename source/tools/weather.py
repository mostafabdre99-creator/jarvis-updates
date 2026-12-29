import httpx

from backend.registry import ToolError, tool

CODES = {0: "صافٍ", 1: "صافٍ غالبًا", 2: "غائم جزئيًا", 3: "غائم", 45: "ضباب", 48: "ضباب متجمد",
         51: "رذاذ خفيف", 53: "رذاذ", 55: "رذاذ كثيف", 56: "رذاذ متجمد", 57: "رذاذ متجمد كثيف",
         61: "مطر خفيف", 63: "مطر", 65: "مطر غزير", 66: "مطر متجمد", 67: "مطر متجمد غزير",
         71: "ثلج خفيف", 73: "ثلج", 75: "ثلج كثيف", 77: "حبيبات ثلج", 80: "زخات خفيفة", 81: "زخات",
         82: "زخات عنيفة", 85: "زخات ثلج", 86: "زخات ثلج كثيفة", 95: "عاصفة رعدية",
         96: "عاصفة رعدية مع برد", 99: "عاصفة رعدية مع برد كثيف"}


@tool("get_weather", "الطقس الحالي وتوقعات الأيام القادمة لمدينة.",
      {"city": {"type": "string", "description": "اسم المدينة. اتركه فارغًا للمدينة الافتراضية."},
       "days": {"type": "integer", "description": "عدد أيام التوقعات من 1 إلى 7"}})
async def get_weather(ctx, city: str = "", days: int = 2):
    city = city or ctx.settings.default_city
    if not city:
        raise ToolError("لم تُحدد مدينة، ولا توجد مدينة افتراضية.")
    try:
        lang = "ar" if any("\u0600" <= c <= "\u06ff" for c in city) else "en"
        geo = await ctx.http.get("https://geocoding-api.open-meteo.com/v1/search",
                                 params={"name": city, "count": 1, "language": lang}, timeout=8)
        geo.raise_for_status()
        places = geo.json().get("results")
        if not places:
            raise ToolError(f"لم أجد مدينة باسم {city}.")
        p = places[0]
        r = await ctx.http.get("https://api.open-meteo.com/v1/forecast", params={
            "latitude": p["latitude"], "longitude": p["longitude"], "timezone": "auto",
            "forecast_days": max(1, min(7, days)),
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m,weather_code",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"}, timeout=8)
        r.raise_for_status()
    except httpx.HTTPError:
        raise ToolError("خدمة الطقس لا تستجيب الآن.")
    data = r.json()
    cur, d = data["current"], data["daily"]
    return {"place": f"{p['name']}, {p.get('country', '')}",
            "now": {"temp_c": cur["temperature_2m"], "feels_like_c": cur["apparent_temperature"],
                    "humidity_pct": cur["relative_humidity_2m"], "wind_kmh": cur["wind_speed_10m"],
                    "condition": CODES.get(cur["weather_code"], "غير معروف")},
            "daily": [{"date": d["time"][i], "condition": CODES.get(d["weather_code"][i], "غير معروف"),
                       "max_c": d["temperature_2m_max"][i], "min_c": d["temperature_2m_min"][i],
                       "rain_chance_pct": d["precipitation_probability_max"][i]} for i in range(len(d["time"]))]}
