# Gorildev Edit: yapay zekalı edit ve video düzenleme uygulaması

İki modu var (üst çubuktan seçilir):

- **✨ Şablon Edit:** CapCut şablonları gibi çalışır, efektleri After Effects tarzındadır. Beğendiğin
  editleri **referans** olarak koyarsın, uygulama tarzı öğrenir ve **ham videolarını** o tarza göre
  otomatik editler. Türkçe komutlarla yönlendirir, timeline'da elle düzeltirsin.
- **✂️ Video Düzenle:** Bir ya da birden fazla videoyu Türkçe komutlarla ya da elle düzenlersin: birleştir,
  sırala, geçiş ekle, kes, hızlandır, döndür, formatla, renk ver, ses ve müzik ayarla, yazı ve altyazı ekle.

## Kurulum

### Kolay yol: `GorildevEdit_Kurulum.exe` (Windows 10/11)
`GorildevEdit_Kurulum.zip` dosyasını aç, içindeki exe'ye çift tıkla, kur. Masaüstüne ve Başlat
menüsüne **Gorildev Edit** kısayolu gelir. Python kurman gerekmez.

- Kurulum dosyası küçük olsun diye iki büyük parça **ilk kullanımda internetten iner**
  (PyPI'dan, doğrulanarak):
  - **FFmpeg** (~39 MB): ilk açılışta arka planda iner, üstte ilerleme çubuğu görünür.
  - **Altyazı motoru** (~78 MB) ve konuşma modeli: ilk kez altyazı oluşturduğunda iner.
  Bunlar bir kez iner, sonra internetsiz çalışır.
- Uygulama açılmazsa bir hata kutusu çıkar. Ayrıntılar **Belgeler\Gorildev Edit\gorildev_edit.log**
  dosyasındadır.

- Windows "Bilgisayarınız korundu" uyarısı verirse: **Ek bilgi → Yine de çalıştır**
  (uygulama imzalı olmadığı için bu uyarı çıkar).
- Videoların, stillerin ve çıktıların **Belgeler\Gorildev Edit** klasöründe durur.
- Eski **Edit Studio** sürümünü kullandıysan önce onu Denetim Masası'ndan kaldır. Videoların ve
  stillerin silinmez, yeni sürüm ilk açılışta onları otomatik olarak **Gorildev Edit** klasörüne taşır.

### Geliştirici yolu
- **Windows:** Python 3.11+ kur, sonra `baslat.bat` dosyasına çift tıkla.
- **Mac / Linux:** `baslat.command` veya `./baslat.sh` dosyasını çalıştır.

## Klasörler (`Calisma/` içinde)

| Klasör | Ne koyacaksın |
|---|---|
| `1_Referanslar/<stil adı>/` | Her stilin kendi örnek editleri |
| `2_Ham_Videolar` | Editlenecek ham videoların |
| `3_Muzik` | Edit müziği. Kesimler bu müziğin ritmine oturur. |
| `4_Ciktilar` | Bitmiş editler (yanında her editin plan dosyası da durur) |
| `5_Gorseller` | Resimler, logolar (şeffaf PNG) ve yeşil ekran videoları |
| `6_Ses_Efektleri` | Kendi ses efektlerin (mp3/wav). 25 hazır efekt zaten uygulamada var. |
| `7_LUT` | Kendi renk paketlerin (`.cube` LUT dosyaları). 7 hazır LUT zaten uygulamada var. |

Dosyaları sürükleyip bırakabilir, **＋** ile ekleyebilir ya da **📂** ile klasörü açıp kopyalayabilirsin.

## Stiller: istediğin kadar

Üstteki menüden stil seçersin, **＋ Yeni stil** ile yenisini açarsın ("Futbol edit", "Vlog", "Gece" gibi).
Her stilin kendi referans klasörü, ayarları ve geçmişi vardır. İki türü var:

- **🔒 Sabit:** Şablon her videoya birebir aynı uygulanır. **Kilitle** işaretliyken komutlar şablonu
  değiştirmez, yalnızca o editi etkiler.
- **🎲 Değişken:** Her editte geçişler, kesim noktaları, efektler ve klip sırası değişir.
  Komutların stile işlenir.

### Geri alma
Her değişiklik (elle ayar, komut, referanstan öğrenme, sıfırlama) kaydedilir.
**↶ Geri al** (Ctrl+Z) ve **↷ İleri al** (Ctrl+Y) ile istediğin adıma dönersin.
Sağ altta "Son değişiklikler" listesi durur.

## Kullanım

1. Stili seç, soldaki **Referanslar** sekmesine örnek editleri koy → **✨ Referanslardan öğren**.
2. Ham videolarını ve müziğini ekle. Müzik sekmesinde kullanılacak şarkıya tıkla.
3. **▶ Bu stille editle** düğmesine bas ya da Asistan sekmesine komut yaz:
   - `daha hızlı kes, flash geçiş, siyah beyaz`
   - `sinematik renk, glow aç, altyazı ekle sarı vurgu, editle`
   - `altyazı kelime kelime, kırmızı vurgu, ortada`
   - `ritme göre kes, rgb kayma ve sarsıntı ekle, uygula`

   Komutta "editle", "uygula" veya "render" geçerse edit hemen başlar.
   **Hızlı önizleme** yarım çözünürlükte, çok daha hızlı render eder.

## Timeline'da elle düzenleme

Edit planı timeline'da görünür. **🎲 Yeni plan** ile render etmeden de plan çıkarabilirsin.

- **Klibe tıkla:** Klip sekmesi açılır. Kaynak videoyu, başlangıç anını, süreyi, hızı, giriş geçişini,
  zoom/sarsıntı efektini değiştir. ▷ ile o klibi oynat.
- **🎲 Yeniden seç:** Sadece o klip için başka bir an seçilir.
- **Sürükle-bırak:** Bir klibi başka klibin üstüne bırakırsan içerikleri yer değiştirir. Kesim zamanları
  yerinde kalır, ritim bozulmaz. ◀ ▶ ile klibi süresiyle birlikte taşıyabilirsin.
- **🔒 Kilitle:** Beğendiğin klipleri kilitle. **↻ Kilitsizleri yenile** ya da yeni edit yaptığında kilitliler
  korunur, gerisi yeniden seçilir.
- **⧉ Kopyala / 🗑 Sil:** Klibi çoğalt ya da çıkar.
- **▶ Bu planı render et:** Timeline'ı olduğu gibi videoya çevirir. "Bu stille editle" ise yeni plan kurar.
- Çıktılar sekmesinden bir edit açınca onun timeline'ı salt okunur görünür. Klibe tıklayınca oraya atlar.

## ✂️ Video Düzenle modu

1. Üstten **✂️ Video Düzenle**'ye geç.
2. Soldaki klasörlerden (Ham videolarım ya da Çıktılar) düzenlemek istediğin videoya tıkla.
3. **Birden fazla videoyu tek video yapmak için:** başka videoların kartındaki **＋**'ya bas ya da onları alttaki
   klip şeridine sürükle. Klipleri şeritte sürükleyerek sıralarsın; klibe tıklayınca sağda o klibin ayarları açılır
   (kırpma, hız, tersten, ses, **geçiş**, kopyala, çıkar).
4. Asistana ne istediğini yaz ya da sağdaki panelden elle ayarla. "Her komuttan sonra otomatik önizle" açıkken her
   değişiklikten sonra hızlı bir önizleme oynar. **🎞 Orijinal** / **👁 Sonuç** ile ikisi arasında geçiş yaparsın.
5. Beğenince **💾 Kaydet** de (ya da "kaydet" yaz). Sonuç **Çıktılar** klasörüne kaydedilir.
   **Orijinal dosyalara hiç dokunulmaz.**

Farklı oranlı videolar (dikey + yatay) aynı boyuta oturtulur: format bölümündeki dolgu seçeneğine göre bulanık arka
plan, siyah kenar ya da kırpma kullanılır. Renk, format, müzik, yazı, altyazı ve solma tüm videoya uygulanır.

Örnek komutlar:

| Ne | Örnek |
|---|---|
| Klipler | "b_roll'u sona ekle", "plaj videosunu başa ekle", "tüm videoları birleştir", "2. klibi sil", "1. ve 3. klibin yerini değiştir", "son klibi başa al", "2. klibi kopyala" |
| Geçiş | "klipler arasına fade geçiş koy", "2. ile 3. klip arasına flash", "geçişleri 1 saniye yap", "geçişleri kaldır" |
| Kesme | "ilk 3 saniyeyi sil", "son 2 saniyeyi kes", "2. klibin ilk 2 saniyesini sil", "10 ile 15 arasını çıkar", "sadece 5-20 arası kalsın", "videoyu 30 saniyeye kısalt" |
| Hız | "2 kat hızlandır" (hepsi), "3. klibi ağır çekim yap", "2 kat yavaşlat", "tersten oynat" |
| Görüntü | "sağa döndür", "aynala", "baş aşağı çevir", "yakınlaştır", "titremeyi azalt" |
| Format | "9:16 yap" (TikTok/Reels), "16:9 yap" (YouTube), "kare yap", "bulanık arka plan", "siyah kenar olsun" |
| Renk | "siyah beyaz yap", "sepya", "sinematik filtre", "daha parlak", "kontrastı artır", "netleştir", "filtreyi kaldır" |
| Ses | "sesi kapat", "2. klibin sesini kapat", "sesi %150 yap", "gürültüyü azalt", "müzik ekle", "müziği kıs" |
| Yazı | "başa 'Merhaba' yazısı ekle üstte sarı", "5. saniyede \"Gol!\" yaz", "sona 'Takip et' yaz", "yazıları sil" |
| Akıllı kurgu | "boşlukları sil", "sessiz yerleri kes", "30 saniyelik özet çıkar", "en iyi anları seç", "müziğin ritmine göre kes" |
| Ses efektleri | "5. saniyeye whoosh sesi ekle", "sona alkış sesi koy", "her geçişe swoosh", "başa boom", "ses efektlerini kaldır" |
| Görüntü efekti | "3. saniyede sallanma efekti", "geçişlere ani zoom", "flaş efekti", "glitch", "videoyu film efektli yap", "rgb ayrışma" |
| Kamera | "yavaşça yakınlaştır" (Ken Burns), "2. klipte sağa kaydır", "kamera hareketini kaldır" |
| Yazı animasyonu | "başa 'Merhaba' yaz pop animasyonlu", "başa daktilo ile 'Selam' yazısı ekle", "yazıları neon yap", "yazılar soldan kayarak gelsin" |
| Katman | "logo.png'yi sağ üste logo yap", "yesil_ekran.mp4'ü yeşil ekran olarak ekle", "b_roll'u sol alta küçük koy" |
| Ses paketi | "sesi dengele", "konuşurken müziği kıs", "robot sesi yap", "sesi incelt / kalınlaştır", "telefon sesi", "eko ekle" |
| Dışa aktarma | "yüksek kalite", "taslak kalite", "tüm formatlarda kaydet" (9:16 + 16:9 + 1:1 birden) |
| Diğer | "altyazı ekle", "sona solma ekle", "geri al", "her şeyi sıfırla", "önizle", "kaydet" |

Klip belirtmeden verilen zaman komutları: "ilk ..." ilk klibe, "son ..." son klibe, "10 ile 15 arası" seçili klibe
uygulanır. Klip belirtmeden verilen hız komutu tüm kliplere uygulanır.

Claude API anahtarı girdiysen serbest cümleler de anlaşılır (ör. "plaj videosunu başa koy, aralarına yumuşak geçiş
ekle, reels formatına getir ve sonuna takip et yazısı koy").

Elle kesme: şeritten klibi seç, altındaki kaynak şeridine tıklayıp videoyu istediğin ana getir, sonra
**⟦ Başlangıç = şu an**, **Bitiş = şu an ⟧** ya da **✂ Silme başı (A)** → **🗑 A'dan buraya kadar sil**. Yapılan her şey
"Yapılanlar" listesinde görünür, ✕ ile tek tek geri alınır; ↶ / Ctrl+Z da çalışır.

### Sağ panel sekmeleri (3.4)

Gruplar başlıklarına tıklayarak katlanır; hangilerinin kapalı olduğu hatırlanır.

| Sekme | İçinde |
|---|---|
| 🪄 Hızlı | Tek tıkla şablonlar (TikTok viral, Vlog, Futbol, Ürün tanıtımı, Doğum günü, Sinematik, Komik), 🧠 akıllı kurgu, 🖼 kapak resmi (thumbnail) |
| ✂ Kurgu | Seçili klibin kesimi, hızı, 📈 hız rampası, kamera hareketi, geçişi; format, renk, görüntü, solma |
| 🎵 Ses | 🎼 müzik kütüphanesi (▶ dinle, Kullan), ses/müzik seviyesi, ses efektleri, ses değiştirici |
| 🅣 Yazı | Yazı ekleme (9 konumlu ızgara), yazılar, 😀 çıkartma & emoji, abone ol / geri sayım, altyazı stili (klasik, kutulu CapCut, neon, sade), emoji, kelime düzeltme, ▬ ilerleme çubuğu |
| ✨ Efekt | Görüntü efektleri, resim içinde resim, yeşil ekran, logo |
| 💾 Aktar | Kalite, birden fazla formatta kaydetme, projeler, kısayollar |

### Katman şeridi (3.4)

Klip şeridinin altında yazılar, çıkartmalar, efektler, ses efektleri ve katmanlar sonuç videosunun zamanına göre
renkli satırlarda görünür. Bir öğeyi **sürükle** → zamanını değiştir, **kenarından sürükle** → uzat/kısalt,
**tıkla** → seç (**Delete** ile sil). Önizleme oynarken beyaz çizgi nerede olduğunu gösterir; boş yere tıklamak
önizlemede o ana gider.

Komutla da olur: "sağ üste kalp emojisi koy", "5. saniyede abone ol animasyonu", "3 2 1 geri sayım ekle",
"ilerleme çubuğu ekle", "altyazıyı kutulu yap", "altyazıda 'selem' yerine 'selam' yaz", "ilk klibe hız rampası",
"lofi müzik koy", "tiktok şablonu uygula", "'İNANILMAZ' başlıklı kapak yap".

Klavye kısayolları (Video Düzenle modunda, yazı kutusunda değilken): **L** canlı önizleme, **Boşluk** oynat/durdur, **← →** 1 sn
(Shift ile 5 sn), **I / O** başlangıç/bitiş, **A** silme başı, **B** A'dan buraya sil, **P** önizle, **Ctrl+S** kaydet,
**Ctrl+Z / Ctrl+Y** geri/ileri al, **1–6** panel sekmeleri, **Delete** şeritte seçili öğeyi sil, **/** komut kutusu,
**?** kısayol listesi.

### 3.6.8 yenilikleri: 💎 RÜZO SPECIAL

- **Önce öneri, sonra onay**: video yükleyince hiçbir şey otomatik yapılmaz. Üstteki **💎 RÜZO SPECIAL** modunda (3.6.9: Şablon Edit ve Video Düzenle'nin yanında)
  **Analiz et** → önerileri incele (fade, kesim kararmaları, animasyonlu altyazı, hook, hook başlığı, Reels kapağı) →
  istemediğinin işaretini kaldır → **✂ EDIT** → izle → beğenmediğini zaman çizelgesinden tek tek sil → **💾 Aktar**.
- **Zaman çizelgesi**: tüm izler tek yerde; sürükle, kırp, böl (S), sil (Delete), Ctrl+tekerlek ile yakınlaştır,
  Shift+cetvel ile bölge seç. Soldaki videoyu çizelgeye sürükleyerek araya ekle.
- **🔇 Sessizlik** ve **🥁 Ritim** düğmeleri yalnız öneri hazırlar; onaylamadan video değişmez.
- **🎯 Nesneye yapıştır**: yazı/emoji/görsel seç → "Nesneye yapıştır" → canlı önizlemede nesnenin etrafına kutu çiz.
- **📱 Platformlara kaydet** (Aktar sekmesi), **🔗 bağlantıdan video** (Ham videolarım başlığındaki 🔗),
  **🐞 Sorun bildir** (Ayarlar).

### 3.5 yenilikleri

- **⚡ Canlı önizleme** (düzenleme alanındaki **⚡ Canlı** düğmesi ya da **L**): kaydetmeden, tarayıcıda anında
  önizleme. Klipler, kesimler, hız, donmuş kare, format, renk, yazılar, çıkartmalar, sansür kutuları, logo, ilerleme
  çubuğu, müzik ve ses efektleri görünür. Yaklaşıktır; geçişler, LUT'un tam hali ve ses işlemleri için **👁 Önizle**.
- **🎯 Akıllı kadraj**: Format › Kenarlar › Akıllı kadraj. Yatay videoyu dikeye çevirirken kadraj hareketi ve konuyu
  takip eder. Komut: "akıllı kadraj", "konuyu takip etsin".
- **🚀 Ekran kartıyla kaydetme**: varsayılan olarak kapalı (3.6.3); Ayarlar › "Kaydederken ekran kartını kullan" ›
  Açık seçilirse NVIDIA, Intel, AMD (ve Mac) kodlayıcıları kullanılır. Sorun çıkarsa kendiliğinden işlemciye döner. Kapalıyken bilgisayardaki
  FFmpeg'de libx264 olmasa bile uyumlu bir kodlayıcıyla kaydedilir (3.6.0).
- **✂ Böl / ⏸ Kare dondur / 🔊 klip sesi**: Kurgu sekmesinde, oynatıcıdaki anda. Komut: "burada ikiye böl",
  "3. saniyede kareyi 2 saniye dondur".
- **📈 Ses seviyesi eğrisi**: Ses sekmesinde belli anlarda sesi kıs/aç; noktalar katman şeridinde sürüklenir.
- **🙈 Sansür**: Efekt sekmesi. Bulanık, pikselli ya da siyah bant kutu. Komutla eklenen kutular nesnenin üstüne
  kendiliğinden yerleşir (Claude anahtarı varsa kareye bakarak, yoksa videodaki hareketten tahminle) ve nesneyi video
  boyunca takip eder (3.6.0: hızlı hareket, yaklaşıp uzaklaşma, kayan arka plan ve kısa süre kaybolma durumlarında da).
  Yanlış yere oturursa canlı önizlemede **✏ Kutu çiz** ile nesnenin etrafına bir kutu çiz. Zaman söylenmezse tüm videoya
  uygulanır. Komut: "elindeki şişeye ve fırçaya video boyunca sansür koy", "yüzü bulanıklaştır", "4 ile 8 arasını
  pikselle", "plakayı siyah bantla kapat".
- **✋ Yazı ve emojileri serbestçe taşı** (3.6.0): canlı önizlemede yazıyı / emojiyi sürükleyip ekranın istediğin yerine
  bırak; çift tıklarsan eski konumuna döner.
- **🎵 Müzik ve ses efekti kütüphanesi** (3.6.0): 15 hazır müzik türü (trap, lo-fi, epik, gerilim, eğlenceli, house,
  duygusal, phonk, reggaeton, akustik gitar, motivasyon, retro synthwave, 8-bit oyun, drill, tropikal) ve 42 ses efekti
  (yeni: sihir, sinema braam, dramatik dun-dun, zafer, seviye atlama, robot, tokat, şaşırma, şşşt, kalabalık, kapı,
  telefon, saat, cam kırılması, kuş, ateş, yağmur). Konuşma olduğunda müzik otomatik kısılır (yaklaşık −20 dB).
- **⏹ Tüm işlemleri durdur** (3.6.0): Ayarlar'da ya da işlem çubuğundaki ⏹ ile devam eden kaydetmeyi keser, sıradaki işleri
  iptal eder. 3.6.4'ten beri nesne takibi ve altyazı çıkarma da anında durur, durdurulan komutun değişikliği geri alınır.
- **🗣 Daha anlayışlı yerel asistan** (3.6.0): tırnaksız yazı ("2. saniyeye MERHABA yazısı ekle"), tek mesajda birden çok
  komut ("müzik ekle, sonra 5. saniyeye boom koy"), yazım hataları ("bulanklaştır") ve genel istekler ("daha enerjik
  yap", "profesyonel olsun", "kısalt") anlaşılır; anlaşılmazsa en yakın komutlar önerilir. "neler yapabilirsin" yaz.
- **📋 Kopyala / yapıştır** (3.5.1): sohbetteki yazılar seçilebilir; sağ tıkla kes / kopyala / yapıştır / tümünü seç.
  Mesajlardaki ⧉ kopyalar, ✎ yazdığın komutu düzenlemek için kutuya geri koyar. Komut kutusunda Shift+Enter yeni satır.
- **💬 Altyazı**: "✏ Kelimeleri tek tek düzenle" ile yanlış kelimeyi düzelt ya da sil; "📄 SRT dosyası indir" ile
  YouTube/TikTok'a yüklenecek altyazı dosyası. Komut: "altyazıyı srt olarak indir".
- **🪝 Hook**: Hızlı sekmesi. Videonun en çarpıcı 2,5 saniyesini başa koyar, flaşla videoya geçer. Komut: "hook ekle".
- **🎙 Podcast sesi**: Ses sekmesi. Konuşmayı netleştirir, uğultuyu ve sert "s" seslerini azaltır. Komut: "podcast sesi yap".
- **🎞 LUT ve renk eşitleme**: Kurgu › Renk paketi. 7 hazır LUT (Teal & Orange, Film, Mat, Altın saat, Gece, Canlı,
  S/B), güç ayarı, kendi `.cube` dosyaların; "klip renklerini eşitle" farklı kameraları birbirine benzetir.
- **⏳ Kaydetme sırası**: Aktar sekmesi. Projeleri sıraya ekle; sen düzenlemeye devam ederken arka arkaya kaydedilir.
  Komut: "sıraya ekle".

## ⬆ Güncellemeler

Yeni sürüm çıktığında uygulamanın üst çubuğunda **⬆ Güncelleme var** düğmesi görünür (uygulama açılışta ve en
fazla 6 saatte bir kendisi denetler; **Ayarlar → Güncellemeleri denetle** ile elle de bakabilirsin). Düğmeye basınca
yenilikler listelenir; **Güncelle ve yeniden başlat** dersen:

- Yalnızca uygulamanın kodu iner (genelde 1 MB'tan küçük), indirilen dosyanın özeti doğrulanır.
- Güncelleme `%LOCALAPPDATA%\Gorildev Edit\kod` klasörüne kurulur (yönetici izni gerekmez), uygulama kendini
  yeniden başlatır.
- Videoların, stillerin, düzenlemelerin ve ayarların etkilenmez.
- Yeni sürüm açılırken sorun çıkarsa uygulama otomatik olarak bir önceki çalışan sürüme döner ve o sürümü tekrar
  önermez.
- Bir sürüm yeni bileşenler gerektiriyorsa ("tam kurulum gerekiyor" yazar) **İndirme sayfasını aç** ile yeni
  kurulum dosyasını indirip üzerine kurarsın.

## Otomatik altyazı

Videolardaki konuşmayı yazıya döker ve CapCut tarzı altyazı ekler: kalın, konturlu, söylenen kelime
renkli ve "pop" animasyonlu.

- Sağ panelde **Altyazı** grubundan ya da "altyazı ekle" komutuyla aç.
- Görünüm: **tek kelime**, **3 kelime + vurgu** veya **cümle**. Konum, boyut, renk, vurgu rengi ve
  büyük harf ayarlanır. Renkler: white, yellow, red, green, cyan, orange, pink, mor ya da `#FF0088` gibi.
- **Altyazı sekmesi → ✨ Konuşmayı yazıya dök** ile önce metni görürsün. Yanlış duyulan kelimeleri satır
  satır düzeltir, istemediğin satırı silersin, sonra **▶ Bu planı render et** dersin.
- İlk kullanımda konuşma tanıma modeli bir kez indirilir (Ayarlar'dan seçilir, önerilen: small, ~480 MB).
  Sonra internetsiz çalışır.

## Toplu edit

**📦 Toplu edit** düğmesi, Ham Videolar klasöründeki her videoyu ayrı ayrı seçili stille editler.
Örneğin 10 video koyarsan 10 ayrı edit çıkar (`edit_<stil>_<video adı>.mp4`).
Hızlı önizleme işaretliyse toplu edit de önizleme kalitesinde yapılır.

## Yapay zeka (Claude)

**⚙ Ayarlar** menüsüne bir Claude API anahtarı girersen:
- Referans videoların karelerine bakar ve tarzı görsel olarak yorumlar,
- Serbest Türkçe konuşmayı anlar.

Anahtar almak için [platform.claude.com](https://platform.claude.com) adresinden hesap açıp API anahtarı
oluştur. Anahtar yalnızca bu bilgisayarda saklanır.

Anahtar olmadan da uygulama çalışır: ölçüm tabanlı analiz yapar, anahtar kelimeli komutları anlar.

## Efektler

Zoom darbesi, kamera sarsıntısı, RGB kayma, glow, film greni, sinema şeritleri, vinyet, ağır çekim,
renk hazırları (sinematik, sıcak, soğuk, siyah-beyaz, vintage, canlı, soluk), sabit yazı, otomatik altyazı
ve 8 geçiş tipi: kesme, fade, flash, zoom, kaydırma, glitch, karartma, karışık.

## Sorun giderme
- Uygulama penceresi açılmayıp tarayıcı açılıyorsa sorun yok, aynı uygulamadır.
- Kurulu sürümde hata olursa `Belgeler\Gorildev Edit\gorildev_edit.log` dosyasına bakılabilir.
- Render çok uzun sürüyorsa önce **Önizleme** ile dene.
- Kurulum dosyasını yeniden üretmek için (geliştirici): `GORILDEV_DEPO=kullanici/depo tools/build_windows.sh`
- Yeni sürüm yayınlamak için: `studio/surum.py` içindeki sürümü artır, `tools/surum_notlari.txt`'yi yaz, sonra
  `GORILDEV_DEPO=kullanici/depo tools/yayinla.sh` (GitHub'da sürüm oluşturur; kurulum dosyası, güncelleme paketi ve
  `guncelleme.json` yüklenir). Ya da Release açmadan: `DEPO_KLASORU=/yol/gorildev-edit tools/depoya_yayinla.sh`,
  ardından depoda commit + push (paket depodaki `guncelleme/` klasörüne konur; uygulama iki kanala da bakar). Yeni bir Python kütüphanesi eklendiyse `tools/en_az_kurulum.txt`'yi o sürüme çek.
