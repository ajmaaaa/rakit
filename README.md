<img src="assets/id.local.Rakit.svg" width="80" alt="Ikon Rakit Berkas">

# Rakit Berkas

Aplikasi Linux untuk mengompres file, mengubah format gambar dan dokumen, serta menyusun halaman PDF. Pilih alat di sidebar, seret file ke jendela, lalu tentukan folder hasil. Perintah yang sama tersedia lewat CLI dan MCP lokal.

## Instalasi

Target utama: Arch Linux dengan Python 3.11+, GTK 4.16+ dan libadwaita 1.6+. Jalankan dari folder proyek. Gunakan `sudo` hanya untuk paket sistem.

```bash
sudo pacman -S --needed python python-gobject gtk4 libadwaita desktop-file-utils uv qpdf libjpeg-turbo oxipng poppler
bash install.sh
```

Pemasang mendaftarkan **Rakit Berkas** dan **Susun PDF** di launcher pengguna, lengkap dengan ikon SVG transparan. Buka menu aplikasi lalu cari `Rakit Berkas`. Jika menu belum diperbarui, tutup dan buka kembali launcher atau jalankan `~/.local/bin/rakit`.

Pemasang menggunakan `uv` untuk SDK MCP dan, bila diperlukan, Pillow serta PyMuPDF. Jika `oxipng` tidak ada di PATH, pemasang dapat membangunnya dengan Cargo. Instalasi awal memerlukan akses ke repositori paket. Konversi berjalan di perangkat, tanpa mengunggah dokumen ke layanan konversi.

Kode terpasang di `~/.local/share/rakit`, sedangkan perintah `rakit` dan `susun-pdf` ada di `~/.local/bin`. Tambahkan folder itu ke PATH bila ingin memakai contoh CLI di bawah. Jalankan lagi `bash install.sh` setelah memperbarui kode.

### Office ke PDF

Fitur ini memerlukan WPS Office untuk Linux dan jembatan lokal `~/.local/bin/wps-to-pdf`. Keduanya **tidak disertakan**. Instalasi WPS saja belum menyediakan perintah tersebut. Jembatan harus menerima dua argumen berupa jalur dokumen sumber dan jalur PDF baru, serta mengembalikan kode keluar nol jika berhasil. Contoh pengujian:

```bash
~/.local/bin/wps-to-pdf laporan.docx hasil-baru.pdf
pdfinfo hasil-baru.pdf
```

Tanpa jembatan ini, menu lain tetap berfungsi. Tata letak hasil ekspor Office bergantung pada font yang terpasang.

## Pilih alat

Seret satu atau beberapa file dari pengelola berkas ke area kerja atau langsung ke nama alat di sidebar. Untuk menambah file, lepaskan di atas daftar yang sudah ada. Seret baris ke posisi baru sebelum memprosesnya. Di **Susun PDF**, seret pratinjau untuk memindahkan halaman satu per satu.

| Menu | Fungsi |
| --- | --- |
| Kompres pintar | Optimalkan PDF, JPG, PNG atau WebP. Tampilkan perbandingan ukuran. |
| Buat arsip | Gabungkan berbagai jenis file ke ZIP atau TAR.XZ. |
| Susun PDF | Seret pratinjau, ketik nomor posisi, putar atau hapus halaman. `Ctrl+Z` membatalkan perubahan. |
| Office ke PDF | Ekspor DOC, DOCX, RTF, XLS, XLSX, PPT, PPTX, WPS, ET atau DPS melalui WPS. |
| Konversi gambar | Simpan sebagai PNG, JPG, WebP, AVIF, BMP atau TIFF. Atur kualitas dan batas sisi terpanjang. |
| Gambar ke PDF | Gabungkan foto sesuai urutan daftar atau buat satu PDF per gambar. Pilih A4 atau ukuran asli pada 96 dpi. |
| Gabung PDF | Satukan PDF lalu pilih halaman dari hasil gabungan. |
| Pisah PDF | Buat satu PDF per halaman atau per kelompok halaman. |
| Pilih halaman | Ambil rentang, ubah urutan atau putar halaman. |
| PDF ke gambar | Ekspor halaman ke PNG, JPG atau WebP pada 36 sampai 600 dpi. |
| PDF ke teks | Ambil teks yang bisa diseleksi. Tidak ada OCR untuk hasil pindai. |

File sumber tidak ditimpa. Hasil menu konversi masuk ke `~/Documents/Rakit/Ekspor` kecuali kamu memilih folder lain. Jika nama hasil sudah ada, Rakit menambahkan nomor. Editor Susun PDF meminta nama file baru saat menyimpan.

### Memilih tingkat kompresi

Mulai dengan **Tanpa penurunan kualitas**. Rakit mengoptimalkan struktur PDF, pengodean JPEG, atau penyimpanan piksel PNG dan WebP. Hasil hanya disimpan jika lebih kecil dari sumber. Besarnya penghematan bergantung pada isi file. Untuk PDF yang ditandatangani secara digital, simpan dokumen asli dan hindari penulisan ulang.

Mode **Seimbang** dan **Ukuran kecil** dapat mengurangi detail gambar. Jika isi file harus kembali persis sampai ke setiap byte, gunakan **Buat arsip**. ZIP lebih umum, sedangkan TAR.XZ bisa lebih padat untuk kumpulan file serupa. Foto atau video yang sudah terkompresi bisa membuat arsip lebih besar dari sumbernya.

## Terminal

```bash
rakit --help
rakit image foto.jpg --format png -o ./hasil
rakit album depan.jpg belakang.png --layout auto
rakit office laporan.docx tabel.xlsx
rakit merge bab1.pdf bab2.pdf --pages '1,4-6,3'
rakit split buku.pdf --group 5
rakit render buku.pdf --pages '2-4' --format jpg --dpi 180
rakit compress scan.pdf foto.jpg --compression lossless
rakit archive laporan.docx data.csv --archive tar.xz
```

Nomor halaman dimulai dari 1. `5-1` membalik urutan dan pilihan kosong berarti semua halaman. `-o` menunjuk folder, bukan nama file. CLI mengembalikan JSON berisi hasil, file yang tidak perlu diperkecil, kesalahan dan ukuran dalam byte. Jika satu file dalam batch gagal, periksa `outputs` dan `errors` karena file lain bisa berhasil.

## MCP untuk asisten AI

Buka **AI & MCP** di aplikasi untuk menyalin konfigurasi atau membuka folder kerja. Instalasi tidak mengubah pengaturan klien AI secara otomatis. Untuk Hermes, jalankan:

```bash
hermes mcp add rakit -- "$HOME/.local/bin/rakit" mcp
hermes mcp test rakit
```

Untuk klien lain, gunakan konfigurasi dari tombol **Salin konfigurasi MCP**. Server berbicara melalui stdio dan tidak membuka port jaringan.

1. Salin file yang boleh diakses AI ke `~/Documents/Rakit/Masukan`.
2. Minta AI memanggil `rakit_files` untuk melihat nama dan ukuran, lalu `rakit_run` untuk memproses file yang dipilih.
3. Ambil hasil di `~/Documents/Rakit/Hasil`. Hasil dapat menjadi masukan untuk perintah berikutnya.

Contoh argumen `rakit_run`:

```json
{"action":"album","files":["Masukan/depan.jpg","Masukan/belakang.png"],"layout":"auto"}
```

MCP menerima maksimal 100 file dengan total 1 GiB per pekerjaan. Gunakan nama relatif dari `rakit_files`. Jalur absolut, subfolder, file tersembunyi dan tautan ditolak. Klien AI dapat melihat nama file dan informasi hasil. Jangan letakkan dokumen yang tidak boleh diakses di kedua folder tersebut.

## Batas pemrosesan

- Gambar animasi dan gambar dengan lebih dari satu bingkai ditolak agar tidak ada bingkai yang hilang. Batas ukuran gambar adalah 65 megapiksel.
- Ekspor per halaman dibatasi hingga 2.000 file per PDF. Pilih rentang yang lebih pendek untuk dokumen besar.
- Buka kunci PDF yang dilindungi sandi sebelum mengolahnya.
- Periksa ketentuan lisensi dependensi, khususnya PyMuPDF dan WPS, sebelum mendistribusikan paket atau biner.
