import os
import re
import requests
import fitz 
from bs4 import BeautifulSoup
from urllib.parse import urljoin

# KONFIGURASI GROQ API
GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
# MODEL
MODEL_NAME = "llama-3.3-70b-versatile"


# HELPER: DETEKSI URL PDF
def _find_pdf_url(article_url: str) -> str | None:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    # Cek konversi OJS /article/view/ -> /article/download/
    if "/article/view/" in article_url:
        download_url = article_url.replace("/article/view/", "/article/download/")
        try:
            test = requests.get(download_url, headers=headers, timeout=10, stream=True)
            if "application/pdf" in test.headers.get("Content-Type", ""):
                return download_url
        except Exception:
            pass

    try:
        response = requests.get(article_url, headers=headers, timeout=10)

        # URL langsung adalah PDF
        if "application/pdf" in response.headers.get("Content-Type", ""):
            return article_url

        soup = BeautifulSoup(response.text, "html.parser")

        # Cari tag <a class="pdf">
        pdf_tag = soup.find("a", class_="pdf")
        if pdf_tag and pdf_tag.get("href"):
            href = pdf_tag["href"]
            if not href.startswith("http"):
                href = urljoin(article_url, href)
            return href.replace("/article/view/", "/article/download/") if "/article/view/" in href else href

        # Cari link yang mengandung keyword PDF
        for a_tag in soup.find_all("a", href=True):
            href = a_tag["href"]
            if any(kw in href.lower() for kw in [".pdf", "/pdf", "download", "fulltext"]):
                if not href.startswith("http"):
                    href = urljoin(article_url, href)
                return href

    except Exception:
        return None

    return None


# HELPER: EKSTRAKSI TEKS DARI PDF
def _extract_text_from_pdf(pdf_url: str) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    try:
        response = requests.get(pdf_url, headers=headers, timeout=15)
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise ValueError(f"Gagal mengunduh PDF: {str(e)}")

    if "application/pdf" not in response.headers.get("Content-Type", ""):
        raise ValueError("URL tidak mengembalikan file PDF yang valid")

    doc = fitz.open(stream=response.content, filetype="pdf")
    text = "".join([page.get_text() for page in doc])
    doc.close()

    # Potong daftar pustaka
    text = re.split(
        r'\b(daftar pustaka|daftar referensi|references|bibliografi|bibliography)\b',
        text,
        flags=re.IGNORECASE
    )[0]

    # Bersihkan whitespace berlebih
    text = re.sub(r'\n+', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()

    # Ambil 3000 kata pertama
    words = text.split()
    text = " ".join(words[:3000])

    # Buang baris pendek (noise)
    lines = [line for line in text.split('. ') if len(line) > 40]
    text = '. '.join(lines)

    return text

# HELPER: PARSING HASIL RINGKASAN MENJADI BBRP BAGIAN
def _parse_summary(raw: str) -> dict:
    result = {
        "identitas": "",
        "kompetensi": "",
        "isi_materi": "",
        "temuan": "",
        "kesimpulan": ""
    }

    patterns = {
        "identitas": r"Identitas Dokumen:\s*(.*?)(?=Kompetensi Utama|$)",
        "kompetensi": r"Kompetensi Utama\s*/\s*Tujuan:\s*(.*?)(?=Isi Materi|$)",
        "isi_materi": r"Isi Materi & Metodologi:\s*(.*?)(?=Inti Pembahasan|$)",
        "temuan": r"Inti Pembahasan & Temuan:\s*(.*?)(?=Kesimpulan|$)",
        "kesimpulan": r"Kesimpulan Keseluruhan:\s*(.*?)$"
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, raw, re.DOTALL | re.IGNORECASE)
        if match:
            result[key] = match.group(1).strip()

    return result

# CORE: RINGKASAN MENGGUNAKAN GROQ API
def summarize(text: str) -> str:
    if not text.strip():
        return ""

    if not GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY tidak ditemukan di environment variables")

    prompt = (
        "Bertindaklah sebagai pakar pendidik dan asisten peneliti senior. "
        "Tugas Anda adalah menyusun ringkasan yang mendalam, informatif, detail, "
        "dan mudah dipahami dari naskah dokumen yang diberikan.\n"
        "Dokumen ini bisa berupa jurnal ilmiah ataupun materi pembelajaran sekolah.\n"
        "Meskipun naskah asli menggunakan Bahasa Inggris atau bahasa asing lainnya, "
        "Anda WAJIB menuliskan seluruh hasil ringkasan dalam Bahasa Indonesia yang "
        "baku, formal, dan mengalir natural.\n\n"
        "PERATURAN KETAT:\n"
        "1. JANGAN mencantumkan daftar pustaka atau bagian referensi apa pun.\n"
        "2. Bagian Kesimpulan wajib ditulis dalam bentuk PARAGRAF padat (bukan poin-poin).\n\n"
        "Format output wajib menggunakan struktur berikut:\n"
        "- Identitas Dokumen: (nama jurnal/studi atau judul materi pembelajaran)\n"
        "- Kompetensi Utama / Tujuan: (fokus masalah, tujuan penelitian, atau target kompetensi)\n"
        "- Isi Materi & Metodologi: (isi pembahasan pokok, konsep utama, atau metodologi)\n"
        "- Inti Pembahasan & Temuan: (fakta penting, data, rumus, atau poin inti materi)\n"
        "- Kesimpulan Keseluruhan: (PARAGRAF UTUH, naratif, mengalir, dan tuntas)\n\n"
        f"[TEKS NASKAH DOKUMEN]\n{text}"
    )

    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": MODEL_NAME,
        "messages": [
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.2,
        "max_tokens": 1024,
    }

    try:
        response = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=60)
        response.raise_for_status()
        data = response.json()
        raw = data["choices"][0]["message"]["content"].strip()
        return _parse_summary(raw)
    except requests.exceptions.Timeout:
        raise ValueError("Request ke Groq API timeout")
    except requests.exceptions.RequestException as e:
        # Tangkap response body asli dari Groq
        error_detail = ""
        if hasattr(e, 'response') and e.response is not None:
            error_detail = e.response.text
        raise ValueError(f"Koneksi gagal ke Groq API: {str(e)} | Detail: {error_detail}")
    except (KeyError, IndexError):
        raise ValueError("Response dari Groq API tidak valid")


# API UTAMA — dipanggil oleh router FastAPI
def summarize_from_url(article_url: str) -> str:
    pdf_url = _find_pdf_url(article_url)
    if not pdf_url:
        raise ValueError("PDF tidak ditemukan atau artikel di balik paywall")

    text = _extract_text_from_pdf(pdf_url)
    if not text.strip():
        raise ValueError("Gagal mengekstrak teks dari PDF")

    return summarize(text)
