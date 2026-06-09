import re
from typing import List, Optional
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import declarative_base, sessionmaker


DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Verse(Base):
    __tablename__ = 'verses'
    
    id = Column(Integer, primary_key=True, index=True)
    text = Column(String, nullable=False)
    poet = Column(String, index=True)
    era = Column(String, index=True)
    first_letter = Column(String(1), index=True) 
    last_letter = Column(String(1), index=True)  


Base.metadata.create_all(bind=engine)


def clean_and_extract_letters(verse_text: str):
    """
    تنظيف البيت واستخراج الحروف بطريقة بايثون الأصلية والآمنة لتجنب أخطاء 500.
    """
    if not verse_text:
        return None, None

    
    diacritics = ['َ', 'ُ', 'ِ', 'ّ', 'ْ', 'ً', 'ٌ', 'ٍ']
    cleaned_text = verse_text
    for d in diacritics:
        cleaned_text = cleaned_text.replace(d, '')

    # ب. الاحتفاظ بالحروف العربية الصافية والمسافات فقط
    allowed_chars = "ابتثجحخدذرزسشصضطظعغفقكلمنهويءآأؤإئىة "
    final_chars = []
    for char in cleaned_text:
        if char in allowed_chars:
            final_chars.append(char)
            
    # دمج الحروف مجدداً وتنظيف الأطراف
    cleaned_text = "".join(final_chars).strip()
    cleaned_text = " ".join(cleaned_text.split())

    # أمان برمي لو أصبح النص فارغاً
    if not cleaned_text or len(cleaned_text) < 1:
        return None, None

    # استخراج الحرف الأول والأخير
    first_letter = cleaned_text[0]
    last_letter = cleaned_text[-1]

    # قواعد المطارحة الذكية (توحيد الحروف سماعياً عند الوقف)
    if last_letter == 'ة': last_letter = 'ه'
    if last_letter == 'ى': last_letter = 'ي'
        
    return first_letter, last_letter

# =====================================================================
# 3. تغذية قاعدة البيانات تلقائياً بالبيانات الأولية التجريبية
# =====================================================================
db = SessionLocal()
if db.query(Verse).count() == 0:
    sample_verses = [
        ("لِكُلِّ شَيءٍ إِذا ما تَمَّ نُقصانُ", "أبو البقاء الرندي", "أندلسي"),
        ("نَصيبُكَ في حَياتِكَ مِن حَبيبٍ", "المتنبي", "عباسي"),
        ("بانت سُعادُ فَقَلبي اليَومَ مَتبولُ", "كعب بن زهير", "مخضرم"),
        ("وَمَن يَجْعَلِ المَعْرُوفَ فِي غَيْرِ أَهْلِهِ", "زهير بن أبي سلمى", "جاهلي"),
        ("لا تَحْسَبَنَّ العِلْمَ يَنْفَعُ وَحْدَهُ", "حافظ إبراهيم", "حديث"),
    ]
    for text, poet, era in sample_verses:
        first, last = clean_and_extract_letters(text)
        if first and last:
            db.add(Verse(text=text, poet=poet, era=era, first_letter=first, last_letter=last))
    db.commit()
db.close()

# =====================================================================
# 4. بناء واجهة برمجة التطبيقات (FastAPI Endpoints)
# =====================================================================
app = FastAPI(title="بيت الشعر API")

class VerseCreate(BaseModel):
    text: str
    poet: str
    era: str

class VerseResponse(BaseModel):
    id: int
    text: str
    poet: str
    era: str
    first_letter: str
    last_letter: str

    model_config = ConfigDict(from_attributes=True)

@app.post("/api/verses/", response_model=VerseResponse)
def add_verse(verse: VerseCreate):
    first, last = clean_and_extract_letters(verse.text)
    if not first or not last:
        raise HTTPException(status_code=400, detail="النص المدخل لا يحتوي على حروف عربية صالحة")
    
    db = SessionLocal()
    new_verse = Verse(text=verse.text, poet=verse.poet, era=verse.era, first_letter=first, last_letter=last)
    db.add(new_verse)
    db.commit()
    db.refresh(new_verse)
    db.close()
    return new_verse

@app.get("/api/verses/browse/", response_model=List[VerseResponse])
def browse_by_letter(letter: str = Query(..., max_length=1)):
    db = SessionLocal()
    verses = db.query(Verse).filter(Verse.first_letter == letter).all()
    db.close()
    return verses

@app.get("/api/game/motaraha/")
def play_motaraha(player_verse: str, expected_letter: str):
    first, last = clean_and_extract_letters(player_verse)
    
    if not first or not last:
        raise HTTPException(status_code=400, detail="البيت المدخل غير مفهوم أو فارغ")
        
    if first != expected_letter:
        return {
            "status": "wrong_turn",
            "message": f"خطأ! يجب أن تبدأ بحرف ({expected_letter})، لكن بيتك بدأ بحرف ({first})"
        }
    
    db = SessionLocal()
    system_reply_verse = db.query(Verse).filter(Verse.first_letter == last).first()
    db.close()
    
    if not system_reply_verse:
        return {
            "status": "game_over_player_wins",
            "message": f"أحسنت! انتهى حرف ({last}) من مستودع النظام. لقد فزت في هذه الجولة!"
        }
        
    return {
        "status": "continue",
        "player_last_letter": last,
        "system_reply": system_reply_verse.text,
        "system_reply_poet": system_reply_verse.poet,
        "next_required_letter": system_reply_verse.last_letter  
    }

if __name__ == "__main__":
    import uvicorn
    # تم تثبيت المنفذ على 8001 لضمان استمرارية العمل دون تعارض
    uvicorn.run(app, host="127.0.0.1", port=8001)