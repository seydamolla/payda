# Sınıf raporu ve atölye ekranı

Rapor `GET /api/v1/learn/rooms/{code}` ile okunur. Öğretmen, yayımlama sırasında verilen yönetim anahtarını `X-Owner` başlığında gönderir. Katılım, rapor ve silme işlemleri sınıf kodunun çevresindeki boşlukları temizler ve harfleri büyütür. Yönetim anahtarı aynen gönderilir. Yanlış anahtar 403 döndürür.

| API alanı | Ekran ve anlamı |
| --- | --- |
| `started` | Tamamlanan kartının paydası. Sınıfa katılan tüm oturumlar. |
| `completed` | Tamamlanan kartının payı. Son soruyu cevaplayan oturumlar. |
| `routes.foundation` | Temel bilgi desteği alan tamamlanmış oturumlar. |
| `routes.strategy` | Yöntem desteği alan tamamlanmış oturumlar. |
| `routes.reading` | İlk soruyu yanlış, sade soruyu doğru cevaplayıp okuma desteğiyle tamamlayan oturumlar. |
| `listened` | En az bir adımda dinleme bildiren tamamlanmış oturum sayısı. Her oturum bir kez sayılır. |
| `wrong_choices` | Devam edenler dahil tüm oturumların ilk sorudaki etiketli yanlışları. |
| `wrong_choices_by_step` | Tüm oturumların adım bazında etiketli yanlışları. Yalnız veri olan adımlar gelir. |
| `routes.direct` | Takip desteği almadan son soruya geçen tamamlanmış oturumlar. |
| `transfer` | Son doğru kartı. Son soruyu doğru cevaplayan tamamlanmış oturumlar. |
| `initial` | İlk doğru kartı. İlk soruyu doğru cevaplayan tamamlanmış oturumlar. |
| `confident_errors` | İlk cevabından emin olup yanlış yapan tamamlanmış oturumlar. |

Dört yolun toplamı `completed` değeridir. Eski sınıflarda sonradan eklenen dinleme ve yanlış alanları bulunmayabilir. Eksik adım için boş liste kullanın. Listelerde her kayıt `{id, ad, count}` biçimindedir. Sıra sayı azalan, eşitlikte kimlik artandır. Ad bulunamazsa kimlik gösterilir. Etiketsiz yanlışlar bu dağılıma girmez.

Örneğin bir oturum dört adımı da yanlış cevaplayarak bitirir ve diğeri ilk yanlışta kalırsa tüm yanlışlar etiketliyken `started=2`, `completed=1` olur. Adım toplamları initial 2, plain 1, probe 1, transfer 1 olur. `wrong_choices` zaten initial kırılımıdır, iki kez toplamayın.

`routes` sıfır değerli yolları içermez. Ekran bu yolları 0 gösterir. Her katılım ayrı oturumdur. Destek yolu ve son cevabın doğruluğu SQLite içindeki `practice.state` kaydının `route` ve `scores.transfer` alanlarında saklanır. Tamamlanınca seçenek ve soru metinleri oturum kaydından çıkarılır.

Rapor, anahtar kontrolünü ve oturum sayımını aynı SQLite okumasında yapar. Eşzamanlı silme durumunda önce başlayan okuma tutarlı bir rapor döndürür. Silmeden sonraki yeni istek reddedilir.

Silme, sınıfı ve ona bağlı tamamlanmış veya açık oturumları kaldırır. Ardından aynı kodla katılım 404, eski yönetim anahtarıyla rapor isteği 403 döner. Daha önce başlamış bir oturum da cevap göndermeye devam edemez. Öğretmen rapora ihtiyaç duyuyorsa silme işleminden önce incelemelidir.
