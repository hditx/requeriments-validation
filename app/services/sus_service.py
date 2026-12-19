from typing import Any, Dict, List

# Cuestionario estandarizado de 10 ítems SUS (Brooke, 1996; Sección 4.2 del documento)
SUS_QUESTIONS: List[Dict[str, Any]] = [
    {"id": 1, "polarity": "positive", "text": "Me gustaría utilizar este enfoque con frecuencia."},
    {"id": 2, "polarity": "negative", "text": "Encuentro este enfoque innecesariamente complejo."},
    {"id": 3, "polarity": "positive", "text": "Pensé que el enfoque era fácil de usar."},
    {"id": 4, "polarity": "negative", "text": "Creo que necesitaría el apoyo de un técnico para poder utilizar este enfoque."},
    {"id": 5, "polarity": "positive", "text": "Encontré que las diversas funciones de este enfoque estaban bien integradas."},
    {"id": 6, "polarity": "negative", "text": "Pensé que había demasiada inconsistencia en este enfoque."},
    {"id": 7, "polarity": "positive", "text": "Imagino que la mayoría de la gente aprendería a usar este enfoque muy rápidamente."},
    {"id": 8, "polarity": "negative", "text": "Encuentro que el enfoque es muy enrevesado/costoso de usar."},
    {"id": 9, "polarity": "positive", "text": "Me sentí muy seguro al utilizar el enfoque."},
    {"id": 10, "polarity": "negative", "text": "Necesitaba aprender muchas cosas antes de poder empezar con este enfoque."},
]

# Referencia empírica reportada en la Sección 4.2 del documento
SUS_EMPIRICAL_BENCHMARK = {
    "mean_score": 88.5,
    "sample_size": 5,
    "grade": "Excelente",
    "reference": "McLellan et al. (2012) / Antonelli et al. (2022)",
}


def compute_sus_score(responses: List[int]) -> float:
    """
    Calcula el puntaje normalizado SUS (0 a 100) según Brooke (1996):
    - Ítems impares (1, 3, 5, 7, 9 -> índices 0, 2, 4, 6, 8): contribución = x_i - 1
    - Ítems pares   (2, 4, 6, 8, 10 -> índices 1, 3, 5, 7, 9): contribución = 5 - x_j
    - Puntaje SUS = 2.5 * suma_total
    """
    if len(responses) != 10:
        raise ValueError("El cuestionario SUS requiere exactamente 10 respuestas.")
    for idx, val in enumerate(responses, start=1):
        if not isinstance(val, int) or val < 1 or val > 5:
            raise ValueError(f"La respuesta al ítem {idx} debe ser un entero entre 1 y 5.")

    odd_sum = sum(responses[i] - 1 for i in (0, 2, 4, 6, 8))
    even_sum = sum(5 - responses[j] for j in (1, 3, 5, 7, 9))
    return round(2.5 * (odd_sum + even_sum), 2)


def classify_sus_grade(score: float) -> str:
    """Clasificación normativa según rangos de usabilidad (McLellan et al., 2012)."""
    if score >= 85.0:
        return "Excelente"
    if score >= 70.0:
        return "Bueno"
    if score >= 50.0:
        return "Aceptable"
    return "Deficiente"
