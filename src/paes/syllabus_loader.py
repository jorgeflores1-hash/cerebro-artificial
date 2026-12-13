"""
Cargador de Temario DEMRE Oficial para PAES
Basado en los documentos oficiales de DEMRE para M1, Ciencias (con electivo Química) y Competencia Lectora.
Fuente: https://portaldemre.demre.cl/paes/factores-seleccion/pruebas-acceso-paes
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from enum import Enum
import json
import os

from .sources import SourceTier, TestType
from .questions import Question, BankType, DifficultyLevel


class SyllabusAxis(Enum):
    """Ejes temáticos por materia."""
    # M1
    M1_NUMBERS = "M1_Numeros"
    M1_ALGEBRA = "M1_Algebra"
    M1_GEOMETRY = "M1_Geometria"
    M1_STATISTICS = "M1_Estadistica"
    M1_PROBABILITY = "M1_Probabilidad"
    
    # Ciencias - Módulo Común
    CIE_PHYSICS = "CIE_Fisica"
    CIE_CHEMISTRY = "CIE_Quimica"
    CIE_BIOLOGY = "CIE_Biologia"
    
    # Ciencias - Electivo Química
    CHEM_ATOMIC = "CHEM_EstructuraAtomica"
    CHEM_BONDING = "CHEM_EnlaceQuimico"
    CHEM_STOICH = "CHEM_Estoicoimetria"
    CHEM_THERMO = "CHEM_Termodinamica"
    CHEM_KINETICS = "CHEM_Cinetica"
    CHEM_EQUILIBRIUM = "CHEM_Equilibrio"
    CHEM_ELECTRO = "CHEM_Electroquimica"
    CHEM_ORGANIC = "CHEM_QuimicaOrganica"
    
    # Lenguaje
    LANG_READING = "LANG_ComprensionLectora"
    LANG_VOCAB = "LANG_Vocabulario"
    LANG_GRAMMAR = "LANG_Gramatica"
    LANG_TEXT_TYPES = "LANG_TiposTextuales"
    LANG_ARGUMENTATION = "LANG_Argumentacion"


@dataclass
class SyllabusTopic:
    """Tema individual del temario DEMRE."""
    topic_id: str
    test_type: str  # "M1", "Ciencias", "Lenguaje"
    axis: SyllabusAxis
    subtopic: str
    description: str
    prerequisites: List[str] = field(default_factory=list)
    weight_estimate: float = 0.0  # Peso estimado en la prueba (0-1)
    difficulty_distribution: Dict[int, float] = field(default_factory=dict)  # Distribución por dificultad
    official_reference: str = ""  # Referencia al documento DEMRE


# =========================================================================
# TEMARIO OFICIAL DEMRE - M1 (Competencia Matemática 1)
# =========================================================================

M1_SYLLABUS = [
    # Eje: Números
    SyllabusTopic("M1_N1", "M1", SyllabusAxis.M1_NUMBERS, "Conjuntos numéricos",
                  "N, Z, Q, R. Operaciones, propiedades, valor absoluto, intervalos",
                  weight_estimate=0.15, difficulty_distribution={1: 0.4, 2: 0.4, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Números"),
    SyllabusTopic("M1_N2", "M1", SyllabusAxis.M1_NUMBERS, "Potencias y raíces",
                  "Leyes de exponentes, notación científica, radicales, racionalización",
                  ["M1_N1"], weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Números"),
    SyllabusTopic("M1_N3", "M1", SyllabusAxis.M1_NUMBERS, "Proporcionalidad y porcentajes",
                  "Razón, proporción directa/inversa, regla de tres, porcentajes, interés simple/compuesto",
                  ["M1_N1"], weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE M1 - Eje Números"),
    
    # Eje: Álgebra
    SyllabusTopic("M1_A1", "M1", SyllabusAxis.M1_ALGEBRA, "Expresiones algebraicas",
                  "Monomios, polinomios, operaciones, factorización, productos notables",
                  weight_estimate=0.12, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Álgebra"),
    SyllabusTopic("M1_A2", "M1", SyllabusAxis.M1_ALGEBRA, "Ecuaciones e inecuaciones",
                  "Lineales, cuadráticas, sistemas 2x2, valor absoluto, modelamiento",
                  ["M1_A1"], weight_estimate=0.15, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE M1 - Eje Álgebra"),
    SyllabusTopic("M1_A3", "M1", SyllabusAxis.M1_ALGEBRA, "Funciones",
                  "Dominio, rango, gráficas, composición, inversa, lineal, cuadrática, raíz cuadrada, valor absoluto",
                  ["M1_A1"], weight_estimate=0.13, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE M1 - Eje Álgebra"),
    
    # Eje: Geometría
    SyllabusTopic("M1_G1", "M1", SyllabusAxis.M1_GEOMETRY, "Geometría plana",
                  "Ángulos, triángulos, cuadriláteros, circunferencia, teoremas (Tales, Pitágoras)",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Geometría"),
    SyllabusTopic("M1_G2", "M1", SyllabusAxis.M1_GEOMETRY, "Geometría analítica",
                  "Puntos, rectas, distancia, pendiente, ecuación de la recta, circunferencia",
                  ["M1_G1"], weight_estimate=0.08, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE M1 - Eje Geometría"),
    SyllabusTopic("M1_G3", "M1", SyllabusAxis.M1_GEOMETRY, "Trigonometría básica",
                  "Razones trigonométricas, triángulo rectángulo, seno/coseno, aplicaciones",
                  ["M1_G1"], weight_estimate=0.07, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Geometría"),
    
    # Eje: Estadística y Probabilidad
    SyllabusTopic("M1_S1", "M1", SyllabusAxis.M1_STATISTICS, "Estadística descriptiva",
                  "Media, mediana, moda, rango, varianza, desviación estándar, cuartiles, box-plot",
                  weight_estimate=0.06, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE M1 - Eje Estadística"),
    SyllabusTopic("M1_P1", "M1", SyllabusAxis.M1_PROBABILITY, "Probabilidad",
                  "Espacio muestral, eventos, probabilidad condicionada, independencia, Bayes, árbol",
                  weight_estimate=0.04, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE M1 - Eje Probabilidad"),
]


# =========================================================================
# TEMARIO OFICIAL DEMRE - CIENCIAS (Módulo Común + Electivo Química)
# =========================================================================

CIENCIAS_COMMON_SYLLABUS = [
    # Física - Módulo Común
    SyllabusTopic("CIE_F1", "Ciencias", SyllabusAxis.CIE_PHYSICS, "Cinemática",
                  "Movimiento rectilíneo, MRU, MRUV, caída libre, gráficas x-t, v-t, a-t",
                  weight_estimate=0.12, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Física"),
    SyllabusTopic("CIE_F2", "Ciencias", SyllabusAxis.CIE_PHYSICS, "Dinámica",
                  "Leyes de Newton, fuerzas (peso, normal, rozamiento, tensión), diagramas de cuerpo libre",
                  weight_estimate=0.12, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Física"),
    SyllabusTopic("CIE_F3", "Ciencias", SyllabusAxis.CIE_PHYSICS, "Trabajo y energía",
                  "Trabajo, energía cinética, potencial, conservación, potencia, colisiones",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Física"),
    SyllabusTopic("CIE_F4", "Ciencias", SyllabusAxis.CIE_PHYSICS, "Ondas y óptica",
                  "Ondas mecánicas, sonido, luz, reflexión, refracción, lentes, espejos",
                  weight_estimate=0.08, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Física"),
    
    # Química - Módulo Común
    SyllabusTopic("CIE_Q1", "Ciencias", SyllabusAxis.CIE_CHEMISTRY, "Estructura atómica",
                  "Modelos atómicos, configuración electrónica, tabla periódica, propiedades periódicas",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Química"),
    SyllabusTopic("CIE_Q2", "Ciencias", SyllabusAxis.CIE_CHEMISTRY, "Enlace químico",
                  "Iónico, covalente, metálico, geometría molecular (VSEPR), polaridad",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Química"),
    SyllabusTopic("CIE_Q3", "Ciencias", SyllabusAxis.CIE_CHEMISTRY, "Estequiometría",
                  "Mol, masa molar, reacciones, balanceo, reactivo limitante, rendimiento",
                  weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Módulo Común Química"),
    SyllabusTopic("CIE_Q4", "Ciencias", SyllabusAxis.CIE_CHEMISTRY, "Disoluciones",
                  "Concentración (molaridad, molalidad, %m/v), dilución, propiedades coligativas",
                  weight_estimate=0.05, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Química"),
    
    # Biología - Módulo Común
    SyllabusTopic("CIE_B1", "Ciencias", SyllabusAxis.CIE_BIOLOGY, "Biología celular",
                  "Célula procariota/eucariota, orgánulos, membrana, transporte, ciclo celular",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Biología"),
    SyllabusTopic("CIE_B2", "Ciencias", SyllabusAxis.CIE_BIOLOGY, "Genética",
                  "ADN, replicación, transcripción, traducción, código genético, mutaciones, herencia mendeliana",
                  weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Módulo Común Biología"),
    SyllabusTopic("CIE_B3", "Ciencias", SyllabusAxis.CIE_BIOLOGY, "Evolución y ecología",
                  "Selección natural, especiación, ecosistemas, cadenas tróficas, impacto ambiental",
                  weight_estimate=0.05, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Módulo Común Biología"),
]

QUIMICA_ELECTIVE_SYLLABUS = [
    # Estructura Atómica Avanzada
    SyllabusTopic("CHEM_A1", "Ciencias", SyllabusAxis.CHEM_ATOMIC, "Modelos atómicos avanzados",
                  "Mecánica cuántica, números cuánticos, orbitales, principio de Aufbau, Hund, Pauli",
                  ["CIE_Q1"], weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_A2", "Ciencias", SyllabusAxis.CHEM_ATOMIC, "Espectroscopía atómica",
                  "Espectros de emisión/absorción, efecto fotoeléctrico, dualidad onda-partícula",
                  ["CHEM_A1"], weight_estimate=0.05, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    
    # Enlace Químico Avanzado
    SyllabusTopic("CHEM_B1", "Ciencias", SyllabusAxis.CHEM_BONDING, "Enlace covalente avanzado",
                  "Hibridación (sp, sp2, sp3), orbitales moleculares, teoría MO, paramagnetismo/diamagnetismo",
                  ["CIE_Q2"], weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_B2", "Ciencias", SyllabusAxis.CHEM_BONDING, "Fuerzas intermoleculares",
                  "Van der Waals, dipolo-dipolo, puentes H, efecto en propiedades físicas",
                  ["CIE_Q2"], weight_estimate=0.08, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    
    # Estoicoimetría Avanzada
    SyllabusTopic("CHEM_S1", "Ciencias", SyllabusAxis.CHEM_STOICH, "Estequiometría de reacciones redox",
                  "Números de oxidación, balanceo (ión-electrón, semi-reacciones), pilas galvánicas, electrólisis",
                  ["CIE_Q3"], weight_estimate=0.12, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_S2", "Ciencias", SyllabusAxis.CHEM_STOICH, "Química analítica",
                  "Valoraciones ácido-base, redox, complejación, precipitación, indicadores, curva de valoración",
                  ["CIE_Q3"], weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    
    # Termodinámica y Cinetica
    SyllabusTopic("CHEM_T1", "Ciencias", SyllabusAxis.CHEM_THERMO, "Termoquímica",
                  "Entalpía, ley de Hess, entalpías de formación/combustión, espontaneidad, Gibbs",
                  ["CIE_Q3"], weight_estimate=0.10, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_T2", "Ciencias", SyllabusAxis.CHEM_THERMO, "Equilibrio químico",
                  "Constante de equilibrio (Kc, Kp), Le Chatelier, solubilidad, producto de solubilidad, pH",
                  ["CIE_Q3"], weight_estimate=0.12, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_K1", "Ciencias", SyllabusAxis.CHEM_KINETICS, "Cinetica química",
                  "Velocidad, ley de velocidad, orden, energía de activación, Arrhenius, catalizadores",
                  ["CIE_Q3"], weight_estimate=0.08, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    
    # Química Orgánica
    SyllabusTopic("CHEM_O1", "Ciencias", SyllabusAxis.CHEM_ORGANIC, "Nomenclatura y estructura",
                  "Hidrocarburos (alcanos, alquenos, alquinos, aromáticos), grupos funcionales, isomeria",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Ciencias - Electivo Química"),
    SyllabusTopic("CHEM_O2", "Ciencias", SyllabusAxis.CHEM_ORGANIC, "Reacciones orgánicas",
                  "Sustitución, adición, eliminación, oxidación-reducción, polímeros, biomoléculas",
                  ["CHEM_O1"], weight_estimate=0.08, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Ciencias - Electivo Química"),
]


# =========================================================================
# TEMARIO OFICIAL DEMRE - LENGUAJE (Competencia Lectora)
# =========================================================================

LENGUAJE_SYLLABUS = [
    SyllabusTopic("LANG_R1", "Lenguaje", SyllabusAxis.LANG_READING, "Localización de información",
                  "Identificar información explícita, localizar datos, seguir instrucciones",
                  weight_estimate=0.15, difficulty_distribution={1: 0.4, 2: 0.4, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Comprensión Lectora"),
    SyllabusTopic("LANG_R2", "Lenguaje", SyllabusAxis.LANG_READING, "Integración e interpretación",
                  "Inferir, relacionar, sintetizar, identificar idea principal, propósito del autor",
                  weight_estimate=0.20, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Lenguaje - Comprensión Lectora"),
    SyllabusTopic("LANG_R3", "Lenguaje", SyllabusAxis.LANG_READING, "Reflexión y evaluación",
                  "Evaluar credibilidad, detectar sesgos, comparar textos, juicio crítico",
                  weight_estimate=0.15, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Lenguaje - Comprensión Lectora"),
    
    SyllabusTopic("LANG_V1", "Lenguaje", SyllabusAxis.LANG_VOCAB, "Vocabulario en contexto",
                  "Significado de palabras, polisemia, context clues, familias léxicas",
                  weight_estimate=0.10, difficulty_distribution={1: 0.4, 2: 0.4, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Vocabulario"),
    SyllabusTopic("LANG_V2", "Lenguaje", SyllabusAxis.LANG_VOCAB, "Figuras retóricas y estilo",
                  "Metáfora, metonimia, ironía, hipérbole, recursos expresivos",
                  weight_estimate=0.08, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Vocabulario"),
    
    SyllabusTopic("LANG_G1", "Lenguaje", SyllabusAxis.LANG_GRAMMAR, "Morfosintaxis",
                  "Clases de palabras, concordancia, regencia, estructura de oraciones",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Gramática"),
    SyllabusTopic("LANG_G2", "Lenguaje", SyllabusAxis.LANG_GRAMMAR, "Cohesión y coherencia",
                  "Conectores, referencias, puntuación, organización textual",
                  weight_estimate=0.08, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Gramática"),
    
    SyllabusTopic("LANG_T1", "Lenguaje", SyllabusAxis.LANG_TEXT_TYPES, "Tipos textuales",
                  "Narrativo, descriptivo, expositivo, argumentativo, instructivo, poético",
                  weight_estimate=0.10, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Tipos Textuales"),
    SyllabusTopic("LANG_T2", "Lenguaje", SyllabusAxis.LANG_TEXT_TYPES, "Estructura textual",
                  "Introducción, desarrollo, conclusión, párrafos, conectores, organización",
                  weight_estimate=0.07, difficulty_distribution={1: 0.3, 2: 0.5, 3: 0.2},
                  official_reference="DEMRE Lenguaje - Tipos Textuales"),
    
    SyllabusTopic("LANG_A1", "Lenguaje", SyllabusAxis.LANG_ARGUMENTATION, "Argumentación",
                  "Tesis, argumentos, contraargumentos, falacias, tipos de razonamiento",
                  weight_estimate=0.12, difficulty_distribution={1: 0.2, 2: 0.5, 3: 0.3},
                  official_reference="DEMRE Lenguaje - Argumentación"),
]


# =========================================================================
# MAPEO COMPLETO POR PRUEBA
# =========================================================================

ALL_SYLLABUS = {
    TestType.M1: M1_SYLLABUS,
    TestType.CIENCIAS: CIENCIAS_COMMON_SYLLABUS + QUIMICA_ELECTIVE_SYLLABUS,
    TestType.LENGUAJE: LENGUAJE_SYLLABUS,
}


def load_official_syllabus(test_type: TestType = None) -> Dict[str, List[SyllabusTopic]]:
    """Carga el temario oficial DEMRE."""
    if test_type:
        return {test_type.value: ALL_SYLLABUS.get(test_type, [])}
    return {tt.value: topics for tt, topics in ALL_SYLLABUS.items()}


def get_topic_by_id(topic_id: str) -> Optional[SyllabusTopic]:
    """Busca un tema por su ID en todo el temario."""
    for topics in ALL_SYLLABUS.values():
        for topic in topics:
            if topic.topic_id == topic_id:
                return topic
    return None


def get_topics_by_test(test_type: TestType) -> List[SyllabusTopic]:
    """Obtiene todos los temas de una prueba específica."""
    return ALL_SYLLABUS.get(test_type, [])


def get_topics_by_axis(axis: SyllabusAxis) -> List[SyllabusTopic]:
    """Obtiene todos los temas de un eje específico."""
    result = []
    for topics in ALL_SYLLABUS.values():
        for topic in topics:
            if topic.axis == axis:
                result.append(topic)
    return result


def get_prerequisites(topic_id: str) -> List[str]:
    """Obtiene los prerrequisitos de un tema."""
    topic = get_topic_by_id(topic_id)
    return topic.prerequisites if topic else []


def export_syllabus_json(filepath: str = None) -> str:
    """Exporta el temario completo a JSON."""
    data = {}
    for test_type, topics in ALL_SYLLABUS.items():
        data[test_type.value] = []
        for topic in topics:
            data[test_type.value].append({
                "topic_id": topic.topic_id,
                "test_type": topic.test_type,
                "axis": topic.axis.value,
                "subtopic": topic.subtopic,
                "description": topic.description,
                "prerequisites": topic.prerequisites,
                "weight_estimate": topic.weight_estimate,
                "difficulty_distribution": topic.difficulty_distribution,
                "official_reference": topic.official_reference,
            })
    
    json_str = json.dumps(data, ensure_ascii=False, indent=2)
    
    if filepath:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(json_str)
    
    return json_str


# =========================================================================
# GENERADOR DE PREGUNTAS BASADO EN TEMARIO
# =========================================================================

class SyllabusQuestionGenerator:
    """Genera preguntas alineadas al temario DEMRE oficial."""
    
    def __init__(self, question_bank: 'PAESQuestionBank'):
        self.question_bank = question_bank
        self.topic_templates = self._load_templates()
    
    def _load_templates(self) -> Dict[str, List[Dict]]:
        """Carga plantillas de preguntas por tema."""
        # En implementación real: cargar desde archivos JSON/plantillas
        # Aquí definimos plantillas base por eje
        return {
            SyllabusAxis.M1_NUMBERS.value: [
                {"template": "Calcula {expr} y expresa el resultado en notación científica.",
                 "skills": ["operaciones", "notacion_cientifica"],
                 "difficulty_range": (1, 2)},
                {"template": "Si {a}% de {b} es {c}, ¿cuánto es {d}% de {b}?",
                 "skills": ["proporcionalidad", "porcentajes"],
                 "difficulty_range": (1, 2)},
            ],
            SyllabusAxis.M1_ALGEBRA.value: [
                {"template": "Resuelve la ecuación: {eq}.",
                 "skills": ["ecuaciones", "factorizacion"],
                 "difficulty_range": (1, 3)},
                {"template": "Dada la función f(x) = {expr}, halla f({val}).",
                 "skills": ["funciones", "evaluacion"],
                 "difficulty_range": (1, 2)},
            ],
            SyllabusAxis.CIE_PHYSICS.value: [
                {"template": "Un móvil parte del reposo con aceleración {a} m/s². ¿Qué distancia recorre en {t} s?",
                 "skills": ["cinematica", "mruv"],
                 "difficulty_range": (1, 2)},
                {"template": "Una fuerza de {f} N actúa sobre una masa de {m} kg. Calcula la aceleración.",
                 "skills": ["dinamica", "newton"],
                 "difficulty_range": (1, 2)},
            ],
            SyllabusAxis.CIE_CHEMISTRY.value: [
                {"template": "¿Cuántos moles hay en {m} g de {sustancia} (Masa molar = {M} g/mol)?",
                 "skills": ["estequiometria", "mol"],
                 "difficulty_range": (1, 2)},
                {"template": "Balancea la ecuación: {reaccion}",
                 "skills": ["balanceo", "estequiometria"],
                 "difficulty_range": (1, 3)},
            ],
            SyllabusAxis.CIE_BIOLOGY.value: [
                {"template": "¿Qué orgánulo es responsable de {funcion} en la célula eucariota?",
                 "skills": ["biologia_celular", "organulos"],
                 "difficulty_range": (1, 2)},
                {"template": "En un cruce {cruce}, ¿cuál es la proporción fenotípica esperada en F2?",
                 "skills": ["genetica", "mendel"],
                 "difficulty_range": (1, 3)},
            ],
            SyllabusAxis.LANG_READING.value: [
                {"template": "Según el texto, ¿cuál de las siguientes afirmaciones es correcta?",
                 "skills": ["localizacion", "inferencia"],
                 "difficulty_range": (1, 2)},
                {"template": "La idea principal del texto es:",
                 "skills": ["idea_principal", "sintesis"],
                 "difficulty_range": (2, 3)},
            ],
        }
    
    def generate_questions_for_topic(self, topic: SyllabusTopic, count: int = 5) -> List[Question]:
        """Genera preguntas para un tema específico usando plantillas."""
        from .questions import Question
        import random
        
        templates = self.topic_templates.get(topic.axis.value, [])
        if not templates:
            return []
        
        questions = []
        for i in range(min(count, len(templates) * 2)):  # Generar hasta 2 por plantilla
            template = random.choice(templates)
            # Generar valores aleatorios para la plantilla
            question_data = self._instantiate_template(template, topic)
            if question_data:
                # Distribuir preguntas entre los tres bancos: 70% training, 20% validation, 10% reserved
                rand = random.random()
                if rand < 0.7:
                    bank_type = BankType.TRAINING
                elif rand < 0.9:
                    bank_type = BankType.GENETIC_VALIDATION
                else:
                    bank_type = BankType.RESERVED_EXAMINATION
                
                q = Question(
                    question_id=f"{topic.topic_id}_gen_{len(self.question_bank.questions)}_{i}",
                    test_type=topic.test_type,
                    axis=topic.axis.value,
                    subtopic=topic.subtopic,
                    skill=question_data.get("skill", topic.axis.value),
                    difficulty=DifficultyLevel(random.randint(*template["difficulty_range"])),
                    source_tier=SourceTier.F5_GENERATED,
                    source_ref=f"auto_gen_{topic.topic_id}",
                    question_text=question_data["question"],
                    options=question_data["options"],
                    correct_answer=question_data["correct"],
                    explanation=question_data.get("explanation", ""),
                    prerequisites=topic.prerequisites,
                    difficulty_estimate=question_data.get("difficulty", 0.5),
                    bank_type=bank_type,
                )
                questions.append(q)
        
        return questions
    
    def _instantiate_template(self, template: Dict, topic: SyllabusTopic) -> Optional[Dict]:
        """Instancia una plantilla con valores aleatorios apropiados."""
        # Implementación simplificada - en producción usar motor de plantillas completo
        import random
        
        template_str = template["template"]
        skills = template.get("skills", [])
        
        # Generar valores según el tema
        if "ecuación" in template_str.lower() or "ecuación" in template_str:
            a = random.randint(2, 10)
            b = random.randint(-20, 20)
            c = random.randint(-20, 20)
            x = -c / a if a != 0 else 0
            question = f"Resuelve: {a}x + ({b}) = {c}"
            options = [f"x = {x:.2f}", f"x = {x+1:.2f}", f"x = {x-1:.2f}", f"x = {-x:.2f}"]
            correct = options[0]
            explanation = f"Despejando x: {a}x = {c-b} → x = {x:.2f}"
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.4, "skill": "ecuaciones"}
        
        if "porcentaje" in template_str.lower() or "%" in template_str:
            base = random.randint(50, 500)
            pct = random.choice([10, 15, 20, 25, 30, 50, 75])
            result = base * pct / 100
            question = f"¿Cuánto es el {pct}% de {base}?"
            options = [str(result), str(result + random.randint(1, 20)), str(result - random.randint(1, 20)), str(result * 2)]
            random.shuffle(options)
            correct = str(result)
            explanation = f"{pct}% de {base} = {base} × {pct}/100 = {result}"
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.3, "skill": "porcentajes"}
        
        if "aceleración" in template_str.lower() or "newton" in template_str.lower():
            f = random.randint(10, 100)
            m = random.randint(2, 20)
            a = f / m
            question = f"Una fuerza de {f} N actúa sobre una masa de {m} kg. ¿Cuál es la aceleración?"
            options = [f"{a:.2f} m/s²", f"{a+1:.2f} m/s²", f"{a-1:.2f} m/s²", f"{a*2:.2f} m/s²"]
            correct = f"{a:.2f} m/s²"
            explanation = f"Segunda ley de Newton: a = F/m = {f}/{m} = {a:.2f} m/s²"
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.4, "skill": "dinamica"}
        
        if "mol" in template_str.lower() or "molar" in template_str.lower():
            m = random.randint(5, 100)
            M = random.choice([18, 44, 58, 98, 180])
            n = m / M
            question = f"¿Cuántos moles hay en {m} g de sustancia (Masa molar = {M} g/mol)?"
            options = [f"{n:.3f} mol", f"{n+0.1:.3f} mol", f"{n-0.1:.3f} mol", f"{n*2:.3f} mol"]
            correct = f"{n:.3f} mol"
            explanation = f"n = m/M = {m}/{M} = {n:.3f} mol"
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.4, "skill": "estequiometria"}
        
        if "celul" in template_str.lower() or "organul" in template_str.lower():
            organelles = {
                "producción de energía": "mitocondria",
                "síntesis de proteínas": "ribosoma",
                "transporte": "aparato de Golgi",
                "fotosíntesis": "cloroplasto"
            }
            func, org = random.choice(list(organelles.items()))
            question = f"¿Qué orgánulo es responsable de {func} en la célula eucariota?"
            options = [org, random.choice([o for o in organelles.values() if o != org]), 
                      random.choice([o for o in organelles.values() if o != org]),
                      random.choice([o for o in organelles.values() if o != org])]
            random.shuffle(options)
            correct = org
            explanation = f"El {org} es responsable de {func}."
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.3, "skill": "biologia_celular"}
        
        if "cruce" in template_str.lower() or "fenotípic" in template_str.lower():
            crosses = ["AA x aa", "Aa x Aa", "Aa x aa", "AA x Aa"]
            cross = random.choice(crosses)
            if cross == "Aa x Aa":
                ratio = "3:1"
            elif cross == "Aa x aa":
                ratio = "1:1"
            else:
                ratio = "1:0"
            question = f"En un cruce {cross}, ¿cuál es la proporción fenotípica esperada en F2?"
            options = [ratio, "1:2:1", "9:3:3:1", "1:1:1:1"]
            random.shuffle(options)
            correct = ratio
            explanation = f"Cruce {cross} → proporción fenotípica {ratio} (Mendel)."
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.4, "skill": "genetica"}
        
        if "texto" in template_str.lower() or "idea principal" in template_str.lower():
            texts = [
                "El cambio climático es uno de los mayores desafíos...",
                "La inteligencia artificial transforma la sociedad...",
                "La biodiversidad es esencial para los ecosistemas..."
            ]
            text = random.choice(texts)
            question = f"Según el texto: '{text[:50]}...', ¿cuál afirmación es correcta?"
            options = ["Opción correcta basada en el texto", "Opción incorrecta 1", "Opción incorrecta 2", "Opción incorrecta 3"]
            random.shuffle(options)
            correct = options[0]
            explanation = "La respuesta se encuentra explícitamente en el texto."
            return {"question": question, "options": options, "correct": correct, "explanation": explanation, "difficulty": 0.3, "skill": "comprension_lectora"}
        
        # Fallback genérico
        return {
            "question": f"Pregunta generada para {topic.subtopic}",
            "options": ["Opción A", "Opción B", "Opción C", "Opción D"],
            "correct": "Opción A",
            "explanation": "Explicación generada automáticamente.",
            "difficulty": 0.5,
            "skill": topic.axis.value
        }
    
    def generate_all_questions(self, test_type: TestType, questions_per_topic: int = 3) -> int:
        """Genera preguntas para todos los temas de una prueba."""
        topics = get_topics_by_test(test_type)
        total = 0
        for topic in topics:
            questions = self.generate_questions_for_topic(topic, questions_per_topic)
            for q in questions:
                self.question_bank.add_question(q)
                total += 1
        return total


# =========================================================================
# FUNCIÓN PRINCIPAL DE CARGA INICIAL
# =========================================================================

def load_complete_syllabus(question_bank: 'PAESQuestionBank') -> Dict[str, int]:
    """Carga el temario completo y genera preguntas iniciales."""
    generator = SyllabusQuestionGenerator(question_bank)
    stats = {}
    
    for test_type in TestType:
        count = generator.generate_all_questions(test_type, questions_per_topic=3)
        stats[test_type.value] = count
        print(f"Generadas {count} preguntas para {test_type.value}")
    
    return stats


if __name__ == "__main__":
    # Exportar temario a JSON
    json_output = export_syllabus_json("docs/demre_syllabus.json")
    print("Temario DEMRE exportado a docs/demre_syllabus.json")
    print(f"Total temas M1: {len(M1_SYLLABUS)}")
    print(f"Total temas Ciencias (común): {len(CIENCIAS_COMMON_SYLLABUS)}")
    print(f"Total temas Química Electivo: {len(QUIMICA_ELECTIVE_SYLLABUS)}")
    print(f"Total temas Lenguaje: {len(LENGUAJE_SYLLABUS)}")