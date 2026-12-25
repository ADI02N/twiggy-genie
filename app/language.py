"""Small tested Hinglish vocabulary; the LLM handles broader paraphrases."""
import re
from datetime import datetime, timedelta, timezone


def translate(text):
    t=text.lower()
    for old,new in (("कम तीखा","mild"),("शाकाहारी","vegetarian"),("मूंगफली","peanut"),("मूँगफली","peanut"),
                    ("से एलर्जी","se allergy"),("की एलर्जी","ki allergy"),("का एलर्जी","ka allergy"),
                    ("एलर्जी","allergy"),("नहीं","no"),("हटाओ","remove"),
                    ("काजू","tree nut"),("बादाम","tree nut"),("अखरोट","tree nut"),("पिस्ता","tree nut"),
                    ("बिना","without"),("दूध","milk"),("तीखा","spicy"),("जैन","jain"),("डोसा","dosa"),
                    ("पनीर","paneer"),("चावल","rice"),("मिनट","minutes"),("रुपये","rupees"),("दो","two"),
                    ("हाँ","yes"),("kam teekha","mild"),("zyada teekha","spicy"),("shakahari","vegetarian"),
                    ("moongfali","peanut"),("moongphali","peanut"),("mungfali","peanut"),("mungphali","peanut"),
                    ("shengdana","peanut"),("singdana","peanut"),
                    ("panner","paneer"),("paner","paneer"),
                    ("withou","without"),("wihtout","without"),("widout","without"),
                    ("doodh","milk"),("bina","without"),("make that","make it")):
        t=re.sub(r"(?<![a-z])"+re.escape(old)+r"(?![a-z])",new,t)
    t=t.translate(str.maketrans("०१२३४५६७८९","0123456789"))
    t=re.sub(r"\b(\d+)\s*(?:minutes?|mins?)\s*(?:ke andar|mein|me)\b",r"within \1 minutes",t)
    t=re.sub(r"\b(\d+)\s*(?:rupees|rupaye|rs)?\s*(?:ke andar|tak)\b",r"under \1",t)
    t=re.sub(r"\b(\d+)\s+(?:rupees|rupaye)\b",r"budget \1",t)
    for old,new in (("ek","one"),("do","two"),("teen","three"),("chaar","four")):
        t=re.sub(r"\b"+old+r"\s+(?=dosa|paneer|rice|biryani|idli|plates?)",new+" ",t)
    return t


def time_recommendation(now=None):
    current=now or datetime.now(timezone(timedelta(hours=5,minutes=30)))
    hour=current.hour
    if 5<=hour<11:
        return "show light breakfast options",f"It is breakfast time in India ({current:%H:%M} IST). Here are lighter choices. "
    if 11<=hour<16:
        return "show lunch options",f"It is lunch time in India ({current:%H:%M} IST). Here are matching meal options. "
    return "show dinner options",f"It is {current:%H:%M} IST. Here are meal options for this time. "
