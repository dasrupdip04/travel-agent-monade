"""Local (no API) Devanagari -> Roman Hinglish transliteration, plus Hindi/Hinglish amount parsing.
text_raw stays exactly what the API returned; this only produces the readable Roman `text`."""
import re, difflib

_CONS = {"क":"k","ख":"kh","ग":"g","घ":"gh","ङ":"ng","च":"ch","छ":"chh","ज":"j","झ":"jh","ञ":"ny","ट":"t","ठ":"th","ड":"d","ढ":"dh",
         "ण":"n","त":"t","थ":"th","द":"d","ध":"dh","न":"n","प":"p","फ":"ph","ब":"b","भ":"bh","म":"m","य":"y","र":"r","ल":"l","व":"v",
         "श":"sh","ष":"sh","स":"s","ह":"h","ळ":"l","क़":"q","ख़":"kh","ग़":"g","ज़":"z","ड़":"r","ढ़":"rh","फ़":"f"}
_NUKTA = {"क":"क़","ख":"ख़","ग":"ग़","ज":"ज़","ड":"ड़","ढ":"ढ़","फ":"फ़"}
_MATRA = {"ा":"aa","ि":"i","ी":"ee","ु":"u","ू":"oo","ृ":"ri","े":"e","ै":"ai","ो":"o","ौ":"au","ॉ":"o","ॅ":"e"}
_VOWEL = {"अ":"a","आ":"aa","इ":"i","ई":"ee","उ":"u","ऊ":"oo","ऋ":"ri","ए":"e","ऐ":"ai","ओ":"o","औ":"au","ऑ":"o"}
_DIGIT = {c: str(i) for i, c in enumerate("०१२३४५६७८९")}
# frequent words, spelled the way Mumbai Hinglish is usually typed (also loanwords written in Devanagari)
_WORDS = {
 "है":"hai","हैं":"hain","था":"tha","थी":"thi","थे":"the","हूँ":"hoon","हूं":"hoon","हो":"ho","नहीं":"nahi","नही":"nahi","और":"aur","में":"mein",
 "मैं":"main","मैंने":"maine","हम":"hum","आप":"aap","आपका":"aapka","आपके":"aapke","आपकी":"aapki","को":"ko","से":"se","का":"ka","की":"ki","के":"ke",
 "यह":"yeh","ये":"ye","वह":"woh","वो":"wo","क्या":"kya","कौन":"kaun","कब":"kab","कहाँ":"kahan","कैसे":"kaise","कितना":"kitna","कितने":"kitne",
 "हाँ":"haan","हां":"haan","जी":"ji","ठीक":"theek","अच्छा":"achha","बिल्कुल":"bilkul","बहुत":"bahut","थोड़ा":"thoda","पहले":"pehle","बाद":"baad",
 "लेकिन":"lekin","पर":"par","तो":"toh","भी":"bhi","ही":"hi","सिर्फ":"sirf","बस":"bas","अभी":"abhi","कल":"kal","आज":"aaj","बात":"baat",
 "बताओ":"batao","बताइए":"bataiye","बताइये":"bataiye","बोलिए":"boliye","बोलो":"bolo","सुनिए":"suniye","रुकिए":"rukiye","रुको":"ruko","समझ":"samajh",
 "चाहिए":"chahiye","चाहते":"chahte","करना":"karna","करते":"karte","कर":"kar","दो":"do","दीजिए":"dijiye","भेज":"bhej","भेजना":"bhejna","सोचना":"sochna",
 "पड़ेगा":"padega","पड़ेगी":"padegi","लगेगा":"lagega","जाना":"jaana","जाने":"jaane","लोग":"log","लोगों":"logon","रिया":"Ria","रोहन":"Rohan",
 "थॉमस":"Thomas","कुक":"Cook","इंडिया":"India","ट्रिप":"trip","पैकेज":"package","फ्लाइट":"flight","फ्लाइट्स":"flights","होटल":"hotel","होटल्स":"hotels",
 "बजट":"budget","पेरिस":"Paris","स्विट्जरलैंड":"Switzerland","स्विट्ज़रलैंड":"Switzerland","स्विट्जरलैण्ड":"Switzerland","इंटरलाकेन":"Interlaken",
 "इंटरलेकन":"Interlaken","वेबसाइट":"website","व्हाट्सएप":"WhatsApp","व्हाट्सऐप":"WhatsApp","वॉट्सऐप":"WhatsApp","व्हाट्सअप":"WhatsApp","लिंक":"link",
 "पेमेंट":"payment","डिटेल्स":"details","डिटेल":"detail","प्राइस":"price","कस्टमाइज":"customize","टाइम":"time","कॉल":"call","ओके":"okay",
 "यूरोप":"Europe","वीज़ा":"visa","वीजा":"visa","टिकट":"ticket","डिस्काउंट":"discount","ऑफर":"offer","एक्सपर्ट":"expert","कॉलबैक":"callback",
 "एक":"ek","तीन":"teen","चार":"chaar","पांच":"paanch","पाँच":"paanch","छह":"chhe","छः":"chhe","छ":"chhe","सात":"saat","आठ":"aath","नौ":"nau","दस":"das",
 "ग्यारह":"gyarah","बारह":"barah","तेरह":"terah","चौदह":"chaudah","पंद्रह":"pandrah","पन्द्रह":"pandrah","सोलह":"solah","सत्रह":"satrah","अठारह":"atharah",
 "अट्ठारह":"atharah","उन्नीस":"unnis","बीस":"bees","तीस":"tees","चालीस":"chalis","पचास":"pachaas","साठ":"saath","सत्तर":"sattar","अस्सी":"assi","नब्बे":"nabbe",
 "पच्चीस":"pachchis","पचहत्तर":"pachhattar","सौ":"sau","हज़ार":"hazaar","हजार":"hazaar","लाख":"lakh","करोड़":"crore","डेढ़":"dedh","ढाई":"dhai","सवा":"sawa",
 "रुपये":"rupaye","रुपए":"rupaye","रुपया":"rupaya","प्रति":"per","व्यक्ति":"person","दिन":"din","रात":"raat","रातें":"raatein",
}
_SMALL = {}
def _reg(n, *forms):
    for f in forms: _SMALL[f] = n
for n, forms in enumerate([("shunya","zero"),("ek",),("do",),("teen","tin"),("chaar","char","char"),("paanch","panch","paach","pach"),("chhe","chhah","chhah","che","chhe","chah","chhai"),
    ("saat","sat","saath_"),("aath","ath","aat"),("nau","nao","nav"),("das","dus"),("gyarah","gyaarah","gyarha","giyarah"),("barah","baarah","baraah"),("terah","tairah","teraah"),
    ("chaudah","chaudaah","chodah"),("pandrah","pandra","pandrha"),("solah","sola"),("satrah","satra","sataarah"),("atharah","attharah","atharaah","aththarah","athaarah","atthara"),("unnis","unis","unnees","unnish"),
    ("bees","bis","bis_"),("ikkis","ikkees","ekkis"),("baais","bais","baaees"),("teis","tais","teees"),("chaubis","chaubees","chobis"),("pachchis","pachis","pachchees","pacchis","pachees"),
    ("chhabbis","chabbis","chhabbees"),("sattais","satais","sattaees"),("atthais","athais","atthaees"),("untees","unatis","unatees","untis"),("tees","tis","tees_")]):
    _reg(n, *forms)
for n, forms in {31:("iktis","ikatis","ikattees"),32:("battis","battees","batees"),33:("taintis","tentis"),34:("chauntis","chautis"),35:("paintis","paitis"),36:("chhattis","chattis","chhatees"),
    37:("saintis","saitis"),38:("adtis","artis","adatis"),39:("untalis","untaalis","unchalis"),40:("chalis","chaalis","chaaliis"),41:("iktalis","ektalis"),42:("bayalis","byalis","bayaalis"),
    43:("taintalis","tentalis"),44:("chauvalis","chavalis","chaumalis"),45:("paitalis","paintalis","paitaalis"),46:("chhiyalis","chiyalis","chhiyaalis"),47:("saintalis","saitalis"),
    48:("adtalis","artalis"),49:("unchaas","unanchas","unnanchas","unchas"),50:("pachaas","pachas","pachaash","pachaasa"),51:("ikyavan","ikyaavan","ekyavan"),52:("baavan","bavan","baavann"),
    53:("tirpan","tirpann","tirapan"),54:("chauvan","chauwan","chauvann"),55:("pachpan","pachapan","pachpann"),56:("chhappan","chappan","chhapan"),57:("sattavan","satavan","sattaavan"),
    58:("atthavan","athavan","atthaavan"),59:("unsath","unsaath","unasath"),60:("saath","sath"),61:("iksath","iksaath","ikasath"),62:("baasath","basath","baasat"),63:("tirsath","tirsaath","tiresath"),
    64:("chausath","chaunsath","chausat"),65:("painsath","paisath","painsat"),66:("chhiyasath","chiyasath","chhiyaasath"),67:("adsath","arsath","adsat"),68:("adsath_",),69:("unhattar","unhatar","unahattar"),
    70:("sattar","satar","sattar_"),71:("ikhattar","ikahattar"),72:("bahattar","bahatar"),73:("tihattar","tihatar"),74:("chauhattar","chauhatar"),75:("pachhattar","pachattar","pachhatar","pachahattar"),
    76:("chhihattar","chihattar"),77:("satattar","sattattar"),78:("athattar","atthattar"),79:("unyasi","unaasi","unnasi"),80:("assi","asi"),81:("ikyasi","ekyasi"),82:("bayasi","bayaasi"),
    83:("tirasi","tiraasi"),84:("chaurasi","chaurasi_"),85:("pachasi","pachaasi"),86:("chhiyasi","chiyasi"),87:("sattasi","satasi"),88:("atthasi","athasi"),89:("nawasi","navasi","nawaasi"),
    90:("nabbe","nabbe_","nabbay","nabbey"),91:("ikyanve","ekyanve"),92:("baanve","banve","baanave"),93:("tiranve","tiranave"),94:("chauranve","chauranave"),95:("pachanve","pachaanve"),
    96:("chhiyanve","chiyanve"),97:("sattanve","satanve"),98:("atthanve","athanve"),99:("ninyanve","ninanve","niyanve")}.items():
    _reg(n, *forms)
_SMALL.pop("saath_", None)
_MULT = {"sau": 100, "so": 100, "hazaar": 10**3, "hazar": 10**3, "hajar": 10**3, "hajaar": 10**3, "thousand": 10**3, "k": 10**3,
         "lakh": 10**5, "lakhs": 10**5, "lac": 10**5, "lacs": 10**5, "lakh.": 10**5, "crore": 10**7, "crores": 10**7, "cr": 10**7}
_FRAC = {"dedh": 1.5, "dhai": 2.5, "dhaai": 2.5, "sawa": 1.25, "sava": 1.25, "saade": 0.5}

def _units(word):
    """split a Devanagari word into [consonant-cluster/vowel unit] and romanise with schwa deletion."""
    chars = list(word); i = 0; units = []   # unit = [roman_consonants, vowel or None(inherent a), explicit]
    while i < len(chars):
        c = chars[i]
        if i + 1 < len(chars) and chars[i + 1] == "़" and c in _NUKTA: c = _NUKTA[c]; i += 1
        if c in _CONS:
            cons = _CONS[c]; vowel = None; i += 1
            while i < len(chars) and chars[i] == "्" and i + 1 < len(chars) and (chars[i + 1] in _CONS):
                c2 = chars[i + 1]; i += 2
                if i < len(chars) and chars[i] == "़" and c2 in _NUKTA: c2 = _NUKTA[c2]; i += 1
                cons += _CONS[c2]
            if i < len(chars) and chars[i] == "्": i += 1; vowel = ""      # trailing virama: bare consonant
            elif i < len(chars) and chars[i] in _MATRA: vowel = _MATRA[chars[i]]; i += 1
            units.append([cons, vowel])
        elif c in _VOWEL: units.append(["", _VOWEL[c]]); i += 1
        elif c in ("ं", "ँ"):
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            units.append(["", "m" if nxt in "पफबभम" else "n", True]); i += 1   # nasal, attaches to previous vowel
        elif c == "ः": units.append(["", "h", True]); i += 1
        elif c in _DIGIT: units.append(["", _DIGIT[c], True]); i += 1
        else: i += 1
    out = []
    for k, u in enumerate(units):
        cons, v = u[0], u[1]
        if len(u) == 3: out.append(v); continue
        if v is None:   # inherent 'a': delete at word end and in V C a C V positions
            last = k == len(units) - 1 or all(len(x) == 3 for x in units[k + 1:])
            prev_has_vowel = k > 0 and (units[k - 1][1] is None or units[k - 1][1] != "")
            nxt = units[k + 1] if k + 1 < len(units) else None
            medial = nxt is not None and len(nxt) == 2 and k > 0 and prev_has_vowel and nxt[0] != ""
            v = "" if (last or medial) else "a"
        out.append(cons + v)
    s = "".join(out)
    if len(s) > 3: s = re.sub(r"aa$", "a", s); s = re.sub(r"ee$", "i", s)
    return s

def devanagari_to_roman(text):
    def repl(m):
        w = m.group(0)
        if w in _WORDS: return _WORDS[w]
        return _units(w)
    t = re.sub(r"[\u0900-\u0963\u0966-\u097F]+", repl, text)
    return t.replace("।", ".")

def _key(w):
    w = w.lower()
    w = re.sub(r"(.)\1+", r"\1", w)
    return w

def _small_value(tok):
    t = tok.lower()
    if t in _SMALL: return _SMALL[t]
    k = _key(t)
    for form, v in _SMALL.items():
        if _key(form) == k: return v
    return None

def parse_amounts(text):
    """Find spoken or written rupee amounts in Hinglish text (either script). Returns a list of ints.
    Handles digits ('5 lakh', '2.5 lakh', '₹2,18,600'), number words ('do lakh atharah hazaar chhe sau'),
    and dedh/dhai/sawa. Only returns values >= 1000 (prices), plus any number followed by a multiplier."""
    t = devanagari_to_roman(text).lower().replace("₹", " ").replace("rs.", " ").replace("rs ", " ")
    t = re.sub(r"(\d),(\d)", r"\1\2", t); t = re.sub(r"(\d),(\d)", r"\1\2", t)
    toks = re.findall(r"\d+(?:\.\d+)?|[a-z]+", t)
    out, i = [], 0
    while i < len(toks):
        total = cur = 0; used = False; frac = None; j = i
        while j < len(toks):
            w = toks[j]
            if re.fullmatch(r"\d+(?:\.\d+)?", w): cur += float(w); used = True
            elif w in _FRAC and j + 1 < len(toks) and toks[j + 1] in _MULT: frac = _FRAC[w]; used = True
            elif w in _MULT and (used or total):
                m = _MULT[w]
                if frac is not None: total += frac * m; frac = None
                elif m == 100: cur = (cur or 1) * 100
                else: total += (cur or 1) * m; cur = 0
            elif _small_value(w) is not None and not (w in ("do", "ek", "so") and not used and not (j + 1 < len(toks) and (toks[j + 1] in _MULT or _small_value(toks[j + 1]) is not None))):
                cur += _small_value(w); used = True
            else: break
            j += 1
        if used and j > i:
            val = int(round(total + cur))
            if val >= 1000 or (j - i > 1 and val > 0): out.append(val)
            i = j
        else: i += 1
    return out
