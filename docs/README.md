# Aktar
![Aktar logosu](assets/aktar.png)

Pardus ve ETAP için bağımsız kablosuz dosya aktarım uygulaması. Yansıt uygulamasına bağımlı değildir.

**Geliştirici:** Mahsum Akdemir — mahsum.akd@gmail.com

## Kurulum

Pardus'ta Aktar-Pardus-1.2.deb dosyasına çift tıklayıp paket kurucuyla yükleyin. Alternatif:
```sh
sudo apt install ./Aktar-Pardus-1.2.deb
```
İlk kurulumda eksik bağımlılıklar için Pardus depolarına erişim gerekebilir.
Aktar kurulduktan sonra dosya aktarımı internet gerektirmez.

## Okulun Wi-Fi ağına bağlanmadan aktarım

İki cihazın önceden aynı ağa bağlı olması gerekmez. Aktarım sırasında aralarında yerel bir bağlantı kurulmalıdır. Aktar birbirinden bağımsız iki ağı internet üzerinden birleştirmez.

### Tahta geçici ağ açsın

1. **Tahtadan geçici Wi-Fi aç** seçeneğinde **Geçici ağı başlat** düğmesine basın. Uygulama seçilen Wi-Fi kartının bağlantısını geçici olarak değiştirmeden önce onay ister.
2. Telefonda ilk QR kodunu okutarak Aktar ağına katılın. Kameranız ağ kodunu tanımazsa gösterilen adı ve parolayı Wi-Fi ayarlarında girin. İnternetsiz ağda kalmayı seçin.
3. **Aktarım kodunu göster** düğmesine basın. İkinci QR kodunu okutun ve telefondaki sayfaya tahtada yazan altı haneli PIN kodunu girin.
4. Dosyaları aktardıktan sonra **Oturumu kapat** düğmesine basın.

NetworkManager üzerinden oluşturulan geçici ağ, erişim noktası destekli bir kart ve kullanıcı yetkisi gerektirir. Ağda IP dağıtımı için dnsmasq-base gerekebilir. Kablolu arayüzün ayarları değiştirilmez. Sistemde internet erişimi varsa NetworkManager bunu bağlı cihazlarla paylaşabilir. Paylaşımı yalnızca yetkiniz varsa başlatın. Geçici profil kapatılınca uygulama önceki Wi-Fi bağlantısını geri yüklemeye çalışır. Başka bir ağa elle geçtiyseniz o seçimi korur. Elektrik kesintisi gibi durumlarda geri dönüş garanti edilmez.

### Telefon ağ açsın

1. Telefonda parolalı kişisel erişim noktasını açın. Eski Wi-Fi kartları için telefonun desteklediği durumda 2,4 GHz seçeneğini deneyebilirsiniz.
2. Tahtanın Pardus ağ menüsünden telefonun açtığı ağa bağlanın. Mobil veri paylaşımı açıksa tahtadaki diğer uygulamalar internet paketinizi kullanabilir.
3. Aktar’da **Telefonun erişim noktası** seçeneğini açın. **Ağları yenile** düğmesine basın. Telefonun ağına bağladığınız Wi-Fi kartını seçin.
4. **Aktarımı başlat** düğmesine basın. Aynı telefonla QR kodunu okutun. Bazı telefonlar erişim noktasına bağlı bir cihaza tarayıcıdan ulaşmayı kısıtlayabilir.

### Mevcut yerel ağ

Tahta ve telefon birbirine erişebilen bir ağdaysa **Mevcut yerel ağ** seçeneğinden tahtanın adresini seçip aktarımı başlatın. Bazı okul ağları aynı kablosuz ağa bağlı cihazları birbirinden yalıtır.

## Dosya gönderme ve alma

Telefonda dosya seçin ve **Gönder** düğmesine basın. Tahtada **Kabul** ile onayladığınız dosyalar ev dizinindeki `Aktar/Gelen Dosyalar` klasörüne kaydedilir. Tahtadan telefona göndermek için **Dosya seç** düğmesini veya sürükle bırak alanını kullanın. Bağlanan herkes paylaşıma açılan dosyaları indirebilir. **Kaldır** ile paylaşımı bitirin. Telefondaki **Çıkış** düğmesi o cihazın oturumunu kapatır.

## Wi-Fi denetimi

Wi-Fi kapalıysa **Wi-Fi’yi aç** düğmesi görünür. Donanım anahtarını ve uçak modunu kontrol edin. **Wi-Fi denetimi** menüsünde ağ kartı, durum kodu ve ağ açma desteği (AP) gösterilir. AP desteği yoksa telefonun ağını kullanın. Kart algılanmıyorsa sürücünün ve donanımın kontrol edilmesi gerekir. Wi-Fi kartı bulunmayan bir cihazda bu iki kablosuz yöntem de tek başına çalışmaz.

## Güvenlik ve sınırlamalar

- Yerel HTTP bağlantısı şifreli değildir. Yalnızca güvenilen ağlarda kullanın; hassas veya kişisel veri için uygun değildir.
- QR bağlantısı rastgele oturum anahtarı, PIN ise ek doğrulama içerir. PIN denemeleri sınırlanır. Oturumu gözetimsiz bırakmayın.
- Gelen dosyalar kabul edilene kadar geçici klasörde tutulur. Aynı isimli dosyalar yeniden adlandırılır; mevcut dosyaların üzerine yazılmaz.
- Dosya başına en fazla 1 GiB; bekleyen dosyaların toplamı en fazla 2 GiB. Oturum başına 60 eşzamanlı/bekleyen dosya sınırı.
- Yerel ağda istemci izolasyonu, güvenlik duvarı veya kurumsal ağ kısıtlamaları bağlantıyı engelleyebilir. Bu uygulama ağ güvenlik politikalarını değiştirmez.
- Dosya içeriğini antivirüs gibi incelemez. Bilmediğiniz kaynaktan gelen dosyaları açmayın.
- Android, iOS, Windows ve macOS için tarayıcı tabanlı tasarım vardır; cihazlar üzerinde doğrulama henüz yapılmamıştır.
- Gerçek Wi-Fi erişim noktası, geri yükleme ve Pardus ETAP masaüstü görüntüsü bu geliştirme ortamında test edilmemiştir.

## Kaynak kodundan paket oluşturma

Debian/Pardus üzerinde `dpkg-deb` bulunan bir ortamda:

```sh
sh build.sh
```

Paket `dist/Aktar.deb` olarak oluşturulur. Mimariye özgü ikili dosyalar içermez; GTK ve QR kitaplığı sistem bağımlılığıdır. Python 3.9 veya sonrası gerekir.

Testler:
```sh
python3 -B -m unittest discover -s tests -v
```

Sürüm 1.2.0 için GTK 3 sanal ekranında çalışan uygulama ve mobil ekran boyutunda Chromium ile çift yönlü aktarım, QR okuma, çoklu dosya, kabul ve ret bildirimleri, liste yenileme ve çıkış aynı bilgisayarda denendi. Erişim noktası akışında QR içeriği ve simüle edilmiş ağ geri yüklemesi kontrol edildi. Gerçek tahta, fiziksel telefon veya Wi-Fi kartıyla deneme yapılmadı.

## Deneme ekranları

Aşağıdaki görüntüler yerel deneme oturumuna aittir. Bağlanmak için kendi tahtanızdaki QR kodunu kullanın.

![Bağlantı seçimi](assets/baglanti.png)

![Pardus masaüstü uygulaması](assets/masaustu.png)

![Telefon tarayıcısı](assets/telefon.png)

## Lisans

GNU GPL v3 (LICENSE). Sistem kitaplıkları kendi lisanslarına tabidir.
