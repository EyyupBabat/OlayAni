"""Hashtag ve etiket seçimi (tek kaynak): Dışa aktar formu, AI taslağı ve otomatik yükleme aynı kuralı kullanır. Ağ ve LLM yok.

Sıra: SABİT (#<Yayıncı> #kick #shorts) → kullanıcının ekleri (config youtube.hashtag_ekstra) → oyun/kategori → videoya özel (konuşma, chat,
AI önerisi) → genel havuz. En az EN_AZ, en çok EN_COK. Küfür, kişisel bilgi ve 'resmi/onaylı' izlenimi veren etiket girmez.
AI'ın önerdiği etiket yalnız konuşmada/chat'te/olay açıklamasında karşılığı varsa alınır (uydurma konu etiketi yanıltıcı olur)."""
import re

EN_AZ, HEDEF, EN_COK = 10, 13, 15
SABIT = ["#kick", "#shorts"]            # başına her zaman #<Yayıncı> gelir
HAVUZ = ["#yayınkesiti", "#kickkesitleri", "#komikanlar", "#kicktürkiye", "#yayıncı", "#chattepkisi", "#canlıyayın", "#komikvideolar",
         "#yayınanları", "#eğlence", "#keşfet", "#türkçeyayın"]
# (konuşma + chat + yayın bilgisinde aranan kök, hashtag'ler). Kök kelime BAŞINDA aranır.
KONULAR = [
    (r"gta|los santos|fivem", ["#gta5", "#gtarp"]), (r"valorant|valo\b", ["#valorant"]), (r"cs2|counter|csgo", ["#cs2"]), (r"minecraft", ["#minecraft"]),
    (r"league of|lol\b", ["#leagueoflegends"]), (r"pubg", ["#pubg"]), (r"roblox", ["#roblox"]), (r"fortnite", ["#fortnite"]),
    (r"just chatting|sohbet", ["#sohbet", "#justchatting"]), (r"araba|kaza yap|direksiyon|gaza bas|kask|motor", ["#araba", "#sürüş"]), (r"polis|ekip oto", ["#polis"]),
    (r"helikopter", ["#helikopter"]), (r"kork|çığlık|hayalet|jumpscare", ["#korku", "#korkuanı"]), (r"şarkı|türkü|karaoke", ["#şarkı", "#müzik"]),
    (r"dans", ["#dans"]), (r"yemek|yemeğ|mutfak|pizza|döner", ["#yemek"]), (r"maç|gol\b|futbol|fenerbahçe|galatasaray|beşiktaş", ["#futbol"]),
    (r"kavga|tartış", ["#tartışma"]), (r"troll?\w*", ["#troll"]), (r"bağış|donate", ["#bağış"]),
    (r"patla|bomba", ["#patlama"]), (r"kazandı|yendik|şampiyon", ["#zafer"]), (r"kaybet|yenildi", ["#yenilgi"]), (r"telefon", ["#telefon"]),
    (r"kedi|köpek", ["#hayvanlar"]), (r"okul|sınav|hoca", ["#okul"]), (r"asker", ["#asker"]), (r"para\b|dolar|zengin", ["#para"]),
    (r"kekw|lul|haha|ahah|sjsj|asdas|komik|😂|🤣", ["#gülmekrizi", "#komik"]), (r"oha\b|yuh\b|şok\b|vay be|omg|😱", ["#şaşkınlık", "#şok"]),
    (r"geçmiş olsun|üzül|ağla", ["#duygusal"]),
]
_GENEL = {re.sub(r"[^\w]", "", x).lower() for x in HAVUZ + SABIT + ["#gündem", "#komedi", "#oyun", "#gaming", "#yayın", "#mizah"]}
# Başlık ve hashtag'de istenmeyenler (küfür listesi dışında): argo hitap, cinsellik, şiddet/ölüm, kumar (YouTube kısıtlaması riskli)
UYGUNSUZ = re.compile(r"(?<!\w)(lan|ulan|mal|meme\w*|seks\w*|çıplak\w*|porn\w*|öpüş\w*|ölüm\w*|olum|intihar\w*|öldür\w*|tecavüz\w*|kumar\w*|bahis\w*|casino\w*|"
                      r"uyuşturucu\w*)(?!\w)")
_BOS = {"olay", "olayı", "chat", "video", "yayıncı", "beklenmedik", "tepki", "kesit", "kare", "an", "anlar", "bir", "şimdi", "abi", "oğlum", "tamam", "evet"}
_EMOTE_ADI = re.compile(r"kekw|lul|omegalul|monka|pog|sadge|collectib|clap|xd$")
EMOTE = re.compile(r"\[emote:\d+:([^\]]+)\]")


def kucuk(s):
    return str(s or "").replace("İ", "i").replace("I", "ı").lower()


def anahtar(s):
    """Karşılaştırma anahtarı: '#KICK' = '#kick' (Türkçe I/ı ayrımı yalnız eşleştirmede yok sayılır)."""
    return kucuk(s).replace("ı", "i")


def bicimle(s):
    """'#yarış oyunu!' -> '#yarışoyunu' ; geçersizse ''. (Yalnız rakam YouTube'da hashtag olmaz.)"""
    t = re.sub(r"[^\w]", "", str(s or "").replace("_", "")).strip()
    return "#" + t if 2 <= len(t) <= 30 and not t.isdigit() else ""


def _temiz(t):
    """Küfür/kişisel bilgi ve yanıltıcı ('resmi', 'onaylı'…) ifade yok."""
    from ..uretim import hassas
    from . import oneri
    return not hassas.isaretler(t.lstrip("#")) and not UYGUNSUZ.search(kucuk(t.lstrip("#"))) and not oneri.denetle("ovgu", t.lstrip("#"))


def chat_metni(mesaj):
    """'[emote:37226:KEKW] oha' -> 'KEKW oha'."""
    return re.sub(r"\s+", " ", EMOTE.sub(r" \1 ", str(mesaj or ""))).strip()


def konu_etiketleri(*metinler):
    m = kucuk(" \n ".join(str(x or "") for x in metinler))
    out = []
    for desen, etiketler in KONULAR:
        if re.search(r"(?<!\w)(?:%s)" % desen, m):
            out += etiketler
    return out


def dayanakli(etiketler, *metinler, ad=""):
    """AI önerilerinden yalnız metinde geçenler. Bitişik uydurmanın ('tavuksenaryosu') baştaki gerçek kelimesi ('tavuk') alınır;
    yayıncı adı türevleri ve emote adları atılır."""
    kel = set(re.findall(r"[^\W\d_]+", kucuk(" ".join(str(x or "") for x in metinler))))
    ad = anahtar(re.sub(r"\W", "", ad))
    out = []
    for e in etiketler or []:
        b = re.sub(r"[\W_]", "", kucuk(str(e)))
        if len(b) < 3 or b in _BOS or re.search(r"\d", b) or (ad and ad in anahtar(b)) or _EMOTE_ADI.search(b):
            continue      # rakam: AI'ın iç notu ('kare24'); oyun adları KONULAR'dan gelir
        if b in _GENEL or b in kel or (len(b) >= 4 and any(k.startswith(b) for k in kel)):
            out.append(e)
            continue
        on = [k for k in kel if len(k) >= 5 and b.startswith(k) and k not in _BOS]
        if on:
            out.append("#" + max(on, key=len))
    return out


def hashtag_sec(ad, ekstra=(), ozel=(), kategori="", metin="", hedef=HEDEF):
    """-> ['#<Yayıncı>', '#kick', '#shorts', …] tekrarsız, EN_AZ..EN_COK arası. ad: görünen yayıncı adı; ekstra: kullanıcının sabit ekleri;
    ozel: videoya özel öneriler (dayanakli() süzgecinden geçmiş); metin: konuşma + chat (konu eşleşmesi)."""
    hedef = max(EN_AZ, min(EN_COK, int(hedef or HEDEF)))
    sabit = [ad] + SABIT
    sira = [(x, True) for x in sabit] + [(x, False) for x in [*(ekstra or ()), kategori, *(ozel or ()), *konu_etiketleri(kategori, metin)]]
    out, gorulen = [], set()

    def ekle(x, sabit_mi=False):
        t = bicimle(x)
        if t and anahtar(t) not in gorulen and (sabit_mi or _temiz(t)):
            gorulen.add(anahtar(t))
            out.append(t)
    for x, s in sira:
        if len(out) >= EN_COK - 2 and not s:      # en az iki genel keşif etiketi her zaman sığar
            break
        ekle(x, s)
    ozel_son = len(out)
    for x in HAVUZ:
        if len(out) >= hedef and len(out) - ozel_son >= 2:
            break
        ekle(x)
    return out[:EN_COK]
