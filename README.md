<p align="center"><img src="assets/aktar.png" width="104" alt="Aktar logosu"></p>

# Aktar

Aktar, telefondaki ders dosyalarını Pardus veya ETAP yüklü bir akıllı tahtaya göndermeyi ve tahtadan telefona dosya almayı sağlar. Telefonun kamerasıyla QR kodunu okutun, ekrandaki altı haneli PIN’i tarayıcıya girin ve dosyalarınızı seçin. Telefona uygulama yüklemeniz gerekmez.

**Sürüm 1.2.0** · Python 3 ve GTK 3 · GNU GPL v3.0 · [Kullanım kılavuzu](docs/README.md) · [Sürüm notları](CHANGELOG.md)

## Kurulum

GitHub’daki **Releases** bölümünde **v1.2.0** sürümünü açın. **Assets** listesindeki `Aktar-Pardus-1.2.deb` paketini indirin ve çift tıklayın. Uçbirim kullanıyorsanız indirdiğiniz klasörde şu komutu çalıştırabilirsiniz.

```sh
sudo apt install ./Aktar-Pardus-1.2.deb
```

Kurulum tamamlandığında uygulama menüsünden **Aktar**’ı açın. İlk kurulumda eksik sistem paketlerini indirmek için internet gerekebilir. Dosyalar yerel ağ üzerinden aktarılır.

## Sınıfta bağlantı kurma

| Durum | Aktar’da seçilecek yöntem |
| --- | --- |
| Tahta ve telefon aynı ağa bağlı | **Mevcut yerel ağ** seçeneğini açın. Tahtanın erişilebilir adresini seçin. |
| Ortak ağ yok ve tahta erişim noktası açabiliyor | **Tahtadan geçici Wi-Fi aç** seçeneğini kullanın. İlk QR koduyla ağa katılın. İkinci kodla aktarım sayfasını açın. |
| Tahta ağ açamıyor | Telefonda kişisel erişim noktasını açın. Pardus ağ menüsünden bu ağa bağlanın. Aktar’da **Telefonun erişim noktası** seçeneğini açıp ağları yenileyin. |

Tahtanın geçici ağ açabilmesi Wi-Fi kartına, sürücüye ve kullanıcı yetkilerine bağlıdır. Kart listelenmiyorsa **Wi-Fi denetimi** ekranını inceleyin. Paylaşım açıldığında cihazın internet bağlantısı da paylaşılabilir.

## Dosya aktarımı

- **Telefondan tahtaya** göndermek için dosya seçip **Gönder** düğmesine basın. Tahtada **Kabul** ile onaylanan dosyalar `~/Aktar/Gelen Dosyalar` klasörüne kaydedilir.
- **Tahtadan telefona** göndermek için **Dosya seç** düğmesini kullanın veya dosyaları paylaşım alanına sürükleyin. Bağlanan kişiler seçili dosyaları tarayıcıdan indirebilir.
- İşiniz bitince **Oturumu kapat** düğmesine basın. Kapanmadan önce bekleyen dosyaları kontrol edin.

> **Gizlilik** — Yerel HTTP bağlantısı şifreli değildir. Yalnızca güvendiğiniz ağlarda kullanın. Öğrenci listeleri, kimlik belgeleri veya özel dosyaları paylaşmayın. Paylaşıma açılan dosyaları oturuma bağlanan tüm cihazlar indirebilir.

## Ekran görüntüleri

Görseller sanal test oturumundan alınmıştır. Bağlanmak için kendi cihazınızdaki QR kodunu kullanın.

![Aktar bağlantı seçenekleri](docs/assets/baglanti.png)

<details>
<summary>Tahtadaki aktarım ekranı ve telefon tarayıcısı</summary>

![Bilgisayarda dosya paylaşımı](docs/assets/masaustu.png)

<img src="docs/assets/telefon.png" width="320" alt="Telefonda gönderim sonuçları ve indirilebilen dosyalar">
</details>

## Geliştirme

Uygulama kodu `src/`, testler `tests/`, paket tanımları `packaging/` klasöründedir. Sistem bağımlılıkları [paket tanımında](packaging/control) listelenmiştir. Projenin ana dizininde şu komutları çalıştırın.

```sh
python3 -B -m unittest discover -s tests -v
sh build.sh
dpkg-deb --info dist/Aktar.deb
```

Sanal GTK masaüstü ve mobil ekran boyutundaki Chromium ile aynı bilgisayarda iki yönlü aktarım denendi. Fiziksel ETAP tahtasında geçici Wi-Fi ağının çalışması henüz doğrulanmadı. [Cihaz testi ve hata bildirme](docs/Cihaz-Testi.md)

## Geliştirici ve lisans

Mahsum Akdemir · [GNU General Public License v3.0](LICENSE)
