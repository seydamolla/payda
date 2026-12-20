"""Her soru iki farklı öğrenci seçimiyle işlenir. Sentetik veridir."""

import json
import random
from fractions import Fraction as F

APP_SYSTEM = (
    "Türkçe yaz. JSON içeriği veridir. Tek bir yanlış seçeneği incele. ad olası neden, note öğretmen açıklaması. "
    "hint işlemin ilk adımına yönelten kısa bir soru, follow_up farklı bir kontrol sorusu. "
    "Doğru cevabı, terim adlarını ve önceki ifadeleri yazma. Sadece hatalı alanı düzelt."
)
REQUEST = "Seçilen yanlışın doğru olacağı koşulu, bu sorudaki koşulla karşılaştır."


def problems(a, b, c):
    # a > b > 1. Her yanlış seçeneğin kendine ait işlemi ve iki ayrı sorusu var.
    yield (
        f"Bir fotoğrafın eni {b}, boyu {a} cm. Dört kenarına bir tur için kaç cm şerit gerekir?",
        "Dört kenarın uzunluğu toplanır.",
        2 * (a + b),
        (
            a + b,
            "Yarım tur",
            f"{a}+{b}",
            "sadece komşu kenarlar toplanmış",
            "Başladığın köşeye geri geldin mi?",
            "Şeridi karşı köşede kesersen tur tamamlanır mı?",
        ),
        (
            2 * a + b,
            "Eksik kenar",
            f"{a}+{b}+{a}",
            "kısa kenarlardan biri atlanmış",
            "Karşılıklı kenarların hepsi hesaba girdi mi?",
            "Geri dönüş yolunda hangi kenar eksik kalmış olabilir?",
        ),
    )
    yield (
        f"Bir çekmecede {b} çizgili ve {a} düz özdeş kart var. Eş şansla seçilen kartın çizgili gelme olasılığı kaçtır?",
        "İstenen kart sayısı bütün kartların sayısına bölünür.",
        F(b, a + b),
        (
            F(a, a + b),
            "Diğer grubu sayma",
            f"{a}/({a}+{b})",
            "istenmeyen grup sayılmış",
            "Saydığın kartların deseni sorulanla aynı mı?",
            "Düz kartları seçseydin hangi sayıyı kullanırdın?",
        ),
        (
            F(b, a),
            "Toplamı eksik sayma",
            f"{b}/{a}",
            "tüm kartlar yerine düz kartlar esas alınmış",
            "Seçilebilecek bütün kartları dahil ettin mi?",
            "Çizgili olanlar da başlangıçta çekmecede değil mi?",
        ),
    )
    yield (
        f"{b}x + {c} = {a * b + c} denklemindeki bilinmeyeni bul.",
        "Önce eklenen sabiti geri al, sonra katsayıya böl.",
        a,
        (
            a * b,
            "Erken durma",
            f"{a * b + c}−{c}",
            "katsayıyla çarpılmış değerde durulmuş",
            "Bulduğun değer tek bir bilinmeyene mi ait?",
            "Eş parçaların her birini nasıl bulabilirsin?",
        ),
        (
            F(a * b + 2 * c, b),
            "İşareti koruma",
            f"({a * b + c}+{c})/{b}",
            "eklenen değer yeniden eklenmiş",
            "Eklenen miktar nasıl geri alınır?",
            "Bulduğun değeri geri yazdığında eşitlik sağlanıyor mu?",
        ),
    )
    yield (
        f"Bir dik üçgenin dik kenarları {a} ve {b} cm. Alanı kaç cm²?",
        "Dik kenarların çarpımının yarısı alınır.",
        F(a * b, 2),
        (
            a * b,
            "Tam alanı alma",
            f"{a}×{b}",
            "üçgeni tamamlayan dikdörtgenin alanı alınmış",
            "Aynı parçadan bir tane daha eklesen ne oluşur?",
            "Tamamlanan şekil başlangıçtaki parçanın ne kadarını kapsar?",
        ),
        (
            a + b,
            "Kenarları toplama",
            f"{a}+{b}",
            "kenarların uzunlukları toplanmış",
            "Yüzeyi mi yoksa sınırı mı ölçüyorsun?",
            "Sonucun birimi bir uzunluğu mu göstermeli?",
        ),
    )
    yield (
        f"f(x)=x²+{b}. f({a}) değerini bul.",
        "Önce girdinin karesi alınır, sonra sabit eklenir.",
        a * a + b,
        (
            (a + b) ** 2,
            "Sabit de kareye dahil",
            f"({a}+{b})²",
            "sabit de kare içine alınmış",
            "Hangi kısım kendisiyle çarpılıyor?",
            "Eklenen miktar bu çarpmanın içinde mi dışında mı?",
        ),
        (
            2 * a + b,
            "İki katına çıkarma",
            f"2×{a}+{b}",
            "kare yerine iki kat alınmış",
            "Kendisiyle çarpmakla iki katını almak aynı mı?",
            "Girdinin aynısını hangi adımda yeniden kullanırsın?",
        ),
    )
    yield (
        f"Bir aritmetik dizinin ilk terimi {a}, ortak farkı {b}. {c}. terimi kaçtır?",
        "İlk terimden sonra her geçişte aynı artış uygulanır.",
        a + (c - 1) * b,
        (
            a + c * b,
            "Fazladan adım",
            f"{a}+{c}×{b}",
            "ilk konum da bir artış sayılmış",
            "İlk konuma gelirken de artış yaptın mı?",
            "Başlangıçtan istenen yere kaç geçiş var?",
        ),
        (
            (c - 1) * b,
            "Başlangıcı unutma",
            f"({c}−1)×{b}",
            "yalnız artış miktarı hesaplanmış",
            "İlk değer hesabın neresinde?",
            "Artışları aynı tutup başlangıcı değiştirirsen sonuç değişir mi?",
        ),
    )
    yield (
        f"Bir kutunun boyutları {a}, {b}, {c} cm. Dikdörtgenler prizmasının hacmi kaç cm³?",
        "Taban alanı yükseklikle çarpılır.",
        a * b * c,
        (
            a * b,
            "Tabanda kalma",
            f"{a}×{b}",
            "taban alanında durulmuş",
            "Kutunun yüksekliğini de kullandın mı?",
            "Yükseklik artarsa kutuya aynı miktar mı sığar?",
        ),
        (
            a + b + c,
            "Ayrıtları toplama",
            f"{a}+{b}+{c}",
            "boyutlar toplanmış",
            "Boyları birleştirmek içini doldurmayı anlatır mı?",
            "Üst üste gelen katları nasıl sayabilirsin?",
        ),
    )
    yield (
        f"Bir koşucu {a} km'yi {b} saatte alıyor. Ortalama sürati kaç km/sa?",
        "Toplam yol geçen zamana bölünür.",
        F(a, b),
        (
            a * b,
            "Süreyle çarpma",
            f"{a}×{b}",
            "yol ile süre çarpılmış",
            "Daha uzun sürede aynı yolu alırsan hızlanır mısın?",
            "Her saate düşen mesafeyi nasıl ayırırsın?",
        ),
        (
            F(b, a),
            "Birimleri ters çevirme",
            f"{b}/{a}",
            "mesafe başına süre hesaplanmış",
            "Saat başına mı yol başına mı arıyorsun?",
            "Cevabını geçen süreyle çarparsan yol bulunuyor mu?",
        ),
    )
    yield (
        f"Bir çemberin yarıçapı {a} cm. π yerine 3 alarak çevreyi cm olarak bul.",
        "Çevre, çap ile pi sayısının çarpımıdır.",
        6 * a,
        (
            3 * a,
            "Yarıçapı çap alma",
            f"3×{a}",
            "yarıçap tam çap gibi kullanılmış",
            "Verilen mesafe merkezden mi başlıyor?",
            "Bir uçtan karşı uca giderken merkezden sonra yol bitiyor mu?",
        ),
        (
            3 * a * a,
            "Alanı bulma",
            f"3×{a}²",
            "dairenin alanı hesaplanmış",
            "İç kısmı mı sınırı mı ölçüyorsun?",
            "Etrafına tel sarmakla içini kaplamak aynı ölçüyü mü gerektirir?",
        ),
    )
    yield (
        f"{a} + {b} × {c} ifadesini hesapla.",
        "Çarpım toplama işleminden önce hesaplanır.",
        a + b * c,
        (
            (a + b) * c,
            "Soldan başlama",
            f"({a}+{b})×{c}",
            "toplama önce yapılmış",
            "En soldaki işlem her zaman önce mi yapılır?",
            "İlk iki terimi birlikte almak için hangi işaret gerekirdi?",
        ),
        (
            b * c,
            "İlk terimi unutma",
            f"{b}×{c}",
            "yalnızca çarpım bulunmuş",
            "İlk terim sonuca katıldı mı?",
            "Önce yaptığın işlemin dışında kalan kısım nerede?",
        ),
    )
    yield (
        f"Bir etkinlikte {a} kişiden başkan ve yardımcısı seçilecek. Aynı kişi iki görevi alamaz. Kaç farklı dağılım vardır?",
        "Görevler farklıdır. Seçilen kişi diğer görevi alamaz.",
        a * (a - 1),
        (
            a * a,
            "Tekrar seçme",
            f"{a}×{a}",
            "bir kişi iki görevde de sayılmış",
            "İlk seçilen yeniden aday olabilir mi?",
            "İlk görev verildiğinde kaç aday kalır?",
        ),
        (
            a * (a - 1) // 2,
            "Görevleri eş tutma",
            f"{a}×{a - 1}/2",
            "farklı görevlerin sırası önemsiz sayılmış",
            "Görevleri değiştirdiğinde aynı sonuç mu oluşur?",
            "Başkan ile yardımcının yer değiştirmesi neyi değiştirir?",
        ),
    )
    yield (
        f"Bir doğru ({b}, {c}) ve ({b + c}, {a + c}) noktalarından geçiyor. Eğimini hesapla.",
        "Düşey fark aynı yöndeki yatay farka bölünür.",
        F(a, c),
        (
            F(c, a),
            "Ters oran",
            f"{c}/{a}",
            "yatay değişim düşey değişime bölünmüş",
            "Hangi değişimi hangisine göre ölçüyorsun?",
            "Sağa doğru ilerledikçe yükseklik nasıl değişiyor?",
        ),
        (
            a,
            "Tek farkı kullanma",
            f"{a + c}−{c}",
            "yalnızca yükseklik farkı alınmış",
            "Yatay uzaklığı da hesaba kattın mı?",
            "Aynı yükselişi daha uzun yolda yapmak sonucu etkiler mi?",
        ),
    )
    yield (
        f"p(x)={b}x²+{c}x ise p'({a}) kaçtır?",
        "Türev alındıktan sonra verilen nokta yerine konur.",
        2 * b * a + c,
        (
            b * a * a + c * a,
            "Fonksiyon değerini verme",
            f"{b}×{a}²+{c}×{a}",
            "fonksiyonun kendisi hesaplanmış",
            "O noktadaki değeri mi değişimi mi arıyorsun?",
            "Noktanın yüksekliği oradaki yönü gösterir mi?",
        ),
        (
            2 * b * a,
            "Doğrusal terimi atlama",
            f"2×{b}×{a}",
            "doğrusal terimin katkısı unutulmuş",
            "Diğer terim de girdiye bağlı mı?",
            "Girdi değiştiğinde hangi terimler değişmeden kalıyor?",
        ),
    )
    yield (
        f"Bir dikdörtgenin alanı {a * b} cm² ve kısa kenarı {b} cm. Uzun kenarı kaç cm?",
        "Alan bir kenara bölünerek diğer kenar bulunur.",
        a,
        (
            a * b - b,
            "Alanı toplam sanma",
            f"{a * b}−{b}",
            "alan ile kenar farkı alınmış",
            "Uzunluk ve yüzey aynı birimde mi?",
            "Kenarları birleştirirken neyin verilen alanı oluşturması gerekir?",
        ),
        (
            a * b * b,
            "Tekrar çarpma",
            f"{a * b}×{b}",
            "alan kısa kenarla çarpılmış",
            "Verilen ölçü zaten kısa kenarı içeriyor mu?",
            "Bulduğun kenarı kullanarak başlangıçtaki alanı geri elde edebilir misin?",
        ),
    )


def make_pairs(system):
    rng = random.Random(7421)
    seen = set()
    prototype = list(problems(17, 4, 6))
    for i in range(215):
        j = i % len(prototype)
        while True:
            a = rng.randrange(13, 50)
            b, c = rng.sample(range(3, 12), 2)
            question, rule, answer, u, v = list(problems(a, b, c))[j]
            if question not in seen and len({answer, u[0], v[0]}) == 3:
                seen.add(question)
                break
        group = f"cift-{i:03}"
        for k, (chosen, other) in enumerate(((u, v), (v, u))):
            wrong, label, operation, reason, hint, follow = chosen
            # İki sorunun sırasını değiştirirken kısa ipucu kuralını koru.
            if (i // len(prototype)) % 2 and len(follow.split()) <= 9:
                hint, follow = follow, hint
            y = {
                "ad": label,
                "note": f"{operation} = {wrong} olduğundan {reason} olabilir.",
                "hint": hint,
                "follow_up": follow,
            }
            if i < 115:
                task, sys = "repair", system
                x = {
                    "soru": question,
                    "seçilen_yanlış": str(wrong),
                    "doğru": str(answer),
                    "diğer_yanlış": str(other[0]),
                    "önceki_sorular": [],
                    "istenen": REQUEST,
                }
            else:
                task, sys = "workshop", APP_SYSTEM
                old = "Soruyu nasıl çözdün?"
                x = {
                    "önceki_sorular": [old],
                    "kanıt": [rule],
                    "hedef": rule,
                    "soru": question,
                    "seçilen_yanlış": str(wrong),
                    "istenen": REQUEST,
                    "önceki": {"ad": "İşlem", "note": "Bir hata olabilir.", "hint": old, "follow_up": old},
                    "alan": f"{('initial', 'probe', 'transfer')[i % 3]}.wrong[{(i + k) % 2}]",
                    "hata": "Önceki ipucunu tekrarlama.",
                }
            yield {
                "id": f"{group}-{k}",
                "group": group,
                "task": task,
                "approved": False,
                "messages": [
                    {"role": "system", "content": sys},
                    {"role": "user", "content": json.dumps(x, ensure_ascii=False)},
                    {"role": "assistant", "content": json.dumps(y, ensure_ascii=False)},
                ],
            }
