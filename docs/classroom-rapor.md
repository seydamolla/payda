# Sınıf raporu ve atölye ekranı

Rapor `GET /api/v1/learn/rooms/{code}` ile okunur. Öğretmen, yayımlama sırasında verilen yönetim anahtarını `X-Owner` başlığında gönderir. Ceyhun için aşağıdaki alanların tamamı mevcut atölye ekranıyla eşleşir.

| API alanı | Ekran ve anlamı |
| --- | --- |
| `started` | Tamamlanan kartının paydası. Sınıfa katılan tüm oturumlar. |
| `completed` | Tamamlanan kartının payı. Son soruyu cevaplayan oturumlar. |
| `routes.foundation` | Temel bilgi desteği alan tamamlanmış oturumlar. |
| `routes.strategy` | Yöntem desteği alan tamamlanmış oturumlar. |
| `routes.direct` | Takip desteği almadan son soruya geçen tamamlanmış oturumlar. |
| `transfer` | Son doğru kartı. Son soruyu doğru cevaplayan tamamlanmış oturumlar. |
| `initial` | İlk doğru kartı. İlk soruyu doğru cevaplayan tamamlanmış oturumlar. |
| `confident_errors` | İlk cevabından emin olup yanlış yapan tamamlanmış oturumlar. |

`routes` sıfır değerli yolları içermez. Ekran bu yolları 0 gösterir. Her katılım ayrı oturumdur. Destek yolu ve son cevabın doğruluğu SQLite içindeki `practice.state` kaydının `route` ve `scores.transfer` alanlarında saklanır. Tamamlanınca seçenek ve soru metinleri oturum kaydından çıkarılır.

Rapor, anahtar kontrolünü ve oturum sayımını aynı SQLite okumasında yapar. Eşzamanlı silme durumunda önce başlayan okuma tutarlı bir rapor döndürür. Silmeden sonraki yeni istek reddedilir.

Silme, sınıfı ve ona bağlı tamamlanmış veya açık oturumları kaldırır. Ardından aynı kodla katılım 404, eski yönetim anahtarıyla rapor isteği 403 döner. Daha önce başlamış bir oturum da cevap göndermeye devam edemez. Öğretmen rapora ihtiyaç duyuyorsa silme işleminden önce incelemelidir.

**Prova sonucu:** İki katılım, iki tamamlanan oturum, bir temel bilgi desteği, bir yöntem desteği ve bir doğru son cevap. Hazır örnek ve canlı Ollama taslağı ayrı ayrı yayımlanarak HTTP ve SQLite üzerinden doğrulandı.
