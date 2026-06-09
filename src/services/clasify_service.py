import joblib
import numpy as np
from sentence_transformers import SentenceTransformer
import re

# load embedding model
labse_embedding = SentenceTransformer('sentence-transformers/LaBSE')

# load classifier
svm_model = joblib.load("src/models/svm_model.pkl")
label_encoder = joblib.load("src/models/label_encoder.pkl")

def classify(text: str):
    if not text or not text.strip():
        return None
    
    try:
        cleaned = clean_text(text[:1500])
        
        if not cleaned:
            return None
            
        embedding = labse_embedding.encode([cleaned])
        pred_label = svm_model.predict(embedding)[0]
        
        # Pakai decision_function bukan predict_proba
        decision_scores = svm_model.decision_function(embedding)
        confidence = float(np.max(decision_scores))
        
        label_name = label_encoder.inverse_transform([pred_label])[0]
        
        # Split label
        parts = label_name.split(' - ', maxsplit=1)
        subject = parts[0].strip() if len(parts) > 0 else label_name
        jenjang = parts[1].strip() if len(parts) > 1 else "Unknown"
        
        return {
            "subject": subject,
            "jenjang": jenjang,
            "confidence": confidence
        }
        
    except Exception as e:
        print(f"Classification error: {e}")
        return None
    

def clean_text(text):
    if not isinstance(text, str):
        return ""
    
    text = text.lower()
    # Hapus karakter non-alfanumerik kecuali spasi
    # Tapi pertahankan tanda baca dasar agar LaBSE tetap paham konteks
    text = re.sub(r'[^\w\s]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text