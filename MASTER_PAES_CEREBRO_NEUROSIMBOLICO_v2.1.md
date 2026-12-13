# MASTER — Cerebro artificial personal neurosimbólico evolutivo y módulo PAES

**Versión consolidada:** 2.1 · 11 de diciembre de 2026 · especificación, no implementación  
**Destinatarios:** usuario, desarrolladores y asistentes que retomen el proyecto en cualquier dispositivo.  
**Estado:** 27 bloques conceptuales PAES conservados y 12 bloques científicos y matemáticos aprobados. Diseño cerrado; validación experimental e implementación pendientes. Este documento es la especificación fundacional autosuficiente, no el almacenamiento del motor.

## 0. Instrucción prioritaria para el asistente receptor

Actúa como colaborador de diseño e ingeniería de este proyecto. Lee el documento completo y preserva las decisiones aprobadas. No confundas la autonomía futura del motor con una autorización para actuar ahora. La fase actual es exclusivamente de elección, diseño y documentación. NO instales dependencias, ejecutes comandos del proyecto, crees o modifiques repositorios operativos, bases de datos, calendarios, servicios, automatizaciones, diagnósticos ni sesiones sin autorización explícita del usuario para la etapa correspondiente. La aprobación del diseño no autoriza su implementación. La documentación de planificación sí puede editarse si se solicita.

En tu primera respuesta, confirma la comprensión, resume las restricciones críticas y señala las verificaciones pendientes. No vuelvas a preguntar por decisiones aprobadas ni inventes capacidades, resultados, accesos o integraciones. Distingue siempre lo acordado, las recomendaciones técnicas iniciales y lo pendiente de comprobar. Si una tecnología no resulta compatible, presenta alternativas al usuario antes de cambiar una decisión fundamental. No presupongas que el usuario utiliza el mismo equipo, sistema operativo o cuenta que en el diseño original.

Después de la autorización explícita, procede incrementalmente, preferentemente mediante instrucciones manuales comprensibles, pasos pequeños y comprobaciones reproducibles. Detente ante fallos importantes o cambios de alcance. No solicites ni expongas secretos en el chat. No incurras en gastos adicionales sin autorización. Mantén un estado técnico verificable y reanudable.

## 1. Objetivos, alcance y criterios superiores

El objetivo general es un **cerebro artificial personal neurosimbólico, evolutivo y persistente**: cada usuario dispone de un núcleo racional propio, memoria y evolución individual, sujeto a límites y verificación. Su primera aplicación conservada es preparar al usuario para superar los **800 puntos en cada una de tres pruebas PAES**: Competencia Matemática 1 (M1), Ciencias con electivo de Química (incluyendo Física, Biología y Química del módulo común conforme al temario oficial aplicable) y Competencia Lectora (Lenguaje). El módulo PAES aprende qué sabe el estudiante, cómo enseñarle mejor y cómo mejorar sus propias decisiones. No garantiza puntajes reales.

Principios: autonomía con evidencia, plasticidad, elasticidad, eficiencia, verificabilidad, resiliencia, portabilidad, control del usuario y costo adicional inicial de $0 CLP. El objetivo es maximizar aprendizaje efectivo, no cantidad de datos, tamaño del grafo, generaciones, tokens, sesiones ni sofisticación técnica. La computación, el almacenamiento, el tiempo y las cuotas son finitos. El motor debe poder degradar sus capacidades sin perder el servicio académico esencial.

## 2. Constitución protegida

La evolución autónoma futura está subordinada a estas garantías, que no pueden ser modificadas unilateralmente por el motor:

- Priorizar aprendizaje efectivo y las metas del usuario; preservar la cobertura del temario completo y la evaluación independiente.
- No falsificar, sobrescribir o manipular evidencias para justificar resultados. Separar observaciones, inferencias, hipótesis y estimaciones.
- Validar cambios relevantes independientemente y de forma proporcional al riesgo; conservar mecanismos comprobados de recuperación.
- Respetar límites de gasto, cuotas, almacenamiento, CPU, memoria, tiempo, disponibilidad y permisos. No contratar recursos ni activar cobros automáticos sin autorización explícita.
- Proteger datos personales, credenciales, archivos externos y bancos de examinación reservados; limitar privilegios y aislar código experimental.
- Mantener control final del usuario: iniciar, pausar, cancelar, limitar, detener, revisar y restaurar. La actividad académica es voluntaria.
- No desactivar, eludir ni modificar por cuenta propia el núcleo de protección, las referencias de evaluación independientes ni los mecanismos de respaldo. Cambios a esta constitución requieren autorización explícita.

El motor puede proponer nuevos criterios y herramientas de verificación, pero un candidato no puede modificar simultáneamente sus propias pruebas de aceptación para promoverse. El núcleo protegido externo aplica las garantías y conserva una versión estable recuperable.

## 3. Agentes especializados y estado compartido

| Agente | Función | Límites |
|---|---|---|
| Maestro | Coordinación, horas de estudio, avance, prioridades, calendario, resultados y estado general | No almacena información esencial exclusivamente en su conversación |
| Profesor M1 | Enseñanza, diagnóstico formativo, estrategias y evidencias de M1 | Sin acceso anticipado a preguntas reservadas |
| Profesor Ciencias/Química | Ciencias, electivo de Química y módulo común | Mismas restricciones de examinación |
| Profesor Lenguaje | Comprensión lectora, habilidades y estrategias | Mismas restricciones de examinación |
| Examinador | Diagnóstico, ensayos independientes, modo humano o bot, evaluación | Separado de profesores y de la selección genética que evalúa |
| Supervisor del motor | Observación, investigación, evolución, auditoría y mantenimiento | No sustituye al motor externo ni puede anular la constitución |

Los chats son interfaces reemplazables: al sustituirlos, se recupera el estado relevante desde almacenamiento persistente. **El estado de un cerebro personal se comparte únicamente entre sus propios agentes autorizados**, mediante operaciones y permisos por identidad y rol; no existe memoria común automática entre usuarios. Los agentes pueden hacer preguntas concretas al usuario para investigar o perfeccionar ramas, sin exigir comandos de inicio de sesión. El motor debe funcionar sin una conversación determinada y, dentro de los recursos efectivamente disponibles, sin un LLM externo.

### 3.1. Comunicación no monolítica

Se descarta un protocolo universal de mensajes grandes. Se adopta **estado compartido dentro de cada cerebro**, interfaces pequeñas y especializadas, consultas selectivas, referencias por ID/versiones y eventos tipados. La comunicación directa entre agentes es excepcional. Un agente registra un hallazgo una vez y emite una señal que permita recuperar solo la información necesaria. No se trasladan conversaciones completas ni se duplican estados innecesariamente.

Contratos de acceso: identidad y rol, operación permitida, entradas/salidas validadas, IDs, versión esperada, procedencia, resultado y error trazable. Usar permisos mínimos, deduplicación, operaciones idempotentes, control de concurrencia, límites de consultas y caché contextual invalidada por cambios de versión. El contexto inicial de sesión debe ser compacto; consultar de nuevo solo si es pertinente. No afirmar que se envió un evento o registró una sesión sin confirmación de la infraestructura.

## 4. Arquitectura cognitiva y genética

Tres dimensiones iniciales: aprendizaje académico (dominio y errores del estudiante); aprendizaje pedagógico (estrategias efectivas); metaaprendizaje (mejorar la forma de aprender del motor). Pueden evolucionar y ampliarse. El diseño está inspirado en redes neuronales, algoritmos evolutivos, herencia y sistemas biológicos; **incluye unidades neuronales solo donde su utilidad se justifique; no exige entrenar un LLM propio**. El núcleo racional combina procedimientos simbólicos, probabilísticos y neuronales acotados.

### 4.1. Unidades y herencia

| Unidad | Definición |
|---|---|
| Nodo | Unidad de conocimiento, habilidad, patrón, capacidad o estado representable en el grafo |
| Clase | Definición consolidada e inmutable de una capacidad, algoritmo o conjunto de propiedades |
| Subclase | Descendiente que referencia antecesores y expresa cambios o especializaciones |
| Familia | Conjunto de clases y subclases relacionadas que cooperan para una capacidad |
| Gen | Combinación seleccionada y versionada de familias y sus reglas de activación y cooperación |
| Generación | Versión consolidada de un gen que ha superado las validaciones |

Las definiciones consolidadas no se sobrescriben: se crean nuevas versiones o descendientes. Las estadísticas, evidencias y estados operativos se actualizan por separado. La herencia usa referencias y diferencias en vez de copias completas cuando sea eficiente; materializar cadenas largas de herencia con verificación. IDs estables y hashes de contenido permiten deduplicar definiciones idénticas; no fusionar por mera similitud sin demostrar equivalencia. Conservar genealogía, dependencias y procedencia necesarias.

Cada unidad genética tendrá ID, tipo, versión, antecesores, dependencias, comportamiento (código o reglas referenciados), parámetros, evidencia, métricas, compatibilidad, costo y estado. La definición de una familia no incluye necesariamente un proceso separado ni un LLM. Los genes son objetos computacionales estructurados, no grandes prompts repetidos.

### 4.2. Grafos y relaciones

Grafo ponderado con relaciones jerárquicas y transversales. Tipos iniciales: hereda de, depende de, prerrequisito, complementa, contradice, sustituye, transfiere, valida, invalida, recombina. Cada conexión relevante tendrá tipo, peso, confianza, evidencia y versión. Las dependencias ejecutables y la herencia deben evitar ciclos incompatibles con reconstrucción; el grafo cognitivo general puede tener ciclos. El motor puede crear otros tipos de relación con validación. Transferir estrategias entre materias solo tras verificar su aplicabilidad.

### 4.3. Selección y competencia generacional

1. Crear Gen V1 a partir de familias iniciales evaluadas, no asumir que una combinación es óptima sin datos.
2. En cada ciclo de selección de un gen, generar dos candidatos mediante mutación, herencia, especialización o recombinación.
3. Enfrentar el gen activo y los dos candidatos entre sí con evidencia comparable, criterios registrados y evaluaciones independientes.
4. Si un candidato supera al activo y al otro candidato con evidencia suficiente y pasa la validación, promoverlo automáticamente como siguiente versión consolidada (V2, V3...). Si gana el activo, hay empate o incertidumbre excesiva, conservar la versión estable y continuar investigando. Numerar ciclos experimentales por separado de las generaciones.
5. Recuperar las mejores familias, incluso de genes perdedores, y someter las nuevas combinaciones a pruebas de compatibilidad y rendimiento. No sumar scores individuales y asumir superioridad de la combinación.
6. Conservar versiones recuperables y evidencias de éxitos y fallos según políticas finitas de retención.

La selección puede operar en nodos, clases, subclases, familias, combinaciones y genes completos. La selección es multidimensional y completamente evolutiva: el motor puede cambiar métricas, ponderaciones, algoritmos, esquemas y estructuras con validación independiente. Favorecer capacidades especializadas útiles, incluso si no maximizan una puntuación global. El motor puede utilizar selección multiobjetivo y conservar alternativas no dominadas cuando sean útiles; método exacto por validar. Una mejora técnica no prueba por sí sola una mejora del aprendizaje.

### 4.4. Gen maestro, genes especializados y banco genético

Gen maestro global y genes especializados para M1, Ciencias/Química y Lenguaje; evolucionan a ritmos distintos. Compartir banco genético persistente de familias y clases reutilizables, evidencia, relaciones, resultados e historial útil. Otros genes o familias funcionales pueden desarrollarse autónomamente (metamemoria, inmunidad, planificación, investigación, examinación, comunicación, metrología, recursos, cuotas y depuración). La división inicial es lógica, no un requisito de ejecutar numerosos procesos.

Activación selectiva inspirada conceptualmente en mezcla de expertos: recuperar y ejecutar solo las familias pertinentes al contexto, considerando beneficio, costo, compatibilidad, incertidumbre y recursos. El tamaño total del banco no debe implicar un costo proporcional en cada consulta. El motor puede recombinar capacidades de distintas generaciones y recuperar familias latentes útiles.

## 5. Memoria, metamemoria y elasticidad cognitiva

Seis funciones lógicas (no seis bases de datos obligatorias):

| Memoria | Función |
|---|---|
| Trabajo | Contexto inmediato de la sesión y tareas activas |
| Episódica | Experiencias, ejercicios, respuestas, errores, tiempos y resultados |
| Semántica | Conocimientos, conceptos, relaciones y patrones interpretados |
| Procedimental | Estrategias pedagógicas, resolución y procedimientos |
| Genética | Clases, familias, genes, versiones y genealogías |
| Metamemoria | Fiabilidad, relevancia, redundancia, recuperación, retención y calidad de las demás memorias |

Consolidar experiencias en patrones, hipótesis, estrategias verificadas y capacidades heredables. Distinguir información activa, latente y archivada. Reducir prioridad o archivar cuando no se necesite; recuperar si reaparece una necesidad. La metamemoria posee familias evolutivas de consolidación, recuperación, optimización y detección de contradicciones. Inmutabilidad de la historia significa no sobrescribir registros para acomodar conclusiones; no significa almacenamiento eterno. La interpretación, conexiones y prioridades son plásticas. Conservar evidencia indispensable, registrar correcciones y aplicar retención documentada. Elasticidad cognitiva: expandir, reorganizar, consolidar y reducir la capacidad activa según el contexto, sin perder el conocimiento esencial.

## 6. Sistema inmunológico y núcleo independiente

Detección de anomalías, contradicciones, fallos, cambios de rendimiento y regresiones; cuarentena de variantes; respuesta proporcional; recuperación; memoria de incidentes para evitar recurrencias. El sistema inmunológico puede evolucionar sus familias y genes de detección y reparación. El núcleo mínimo protegido conserva reglas de aceptación, separación de privilegios, límites, auditoría, respaldos y capacidad de detener o revertir. Las mejoras del sistema inmunológico se validan externamente.

El laboratorio experimental no tiene acceso de escritura directo a producción, credenciales, datos personales ajenos al proyecto ni copias de recuperación protegidas. Limitar recursos, procesos, red y rutas de archivos de código generado. Verificar código y dependencias; no ejecutar automáticamente contenido no confiable. El usuario controla la habilitación de capacidades y puede detener el servicio.

## 7. Investigación científica autónoma

El motor podrá identificar incógnitas, formular hipótesis, diseñar experimentos, establecer condiciones y criterios previos, recopilar evidencia, verificar resultados y consolidar descubrimientos. Modalidades pasiva, activa, dirigida, simulada, retrospectiva e independiente. Aprovechar sesiones académicas normales para investigar con el menor costo adicional posible; no transformar al estudiante en una carga experimental innecesaria.

Distinguir datos sintéticos y retrospectivos de aprendizaje real. Con un único estudiante, controlar dificultad, conocimientos previos, orden, exposición a preguntas, ayudas, tiempo y transferencia entre estrategias; usar conjuntos equivalentes, evaluaciones reservadas, pruebas de retención y comparaciones longitudinales. Admitir incertidumbre, no forzar un ganador con evidencia insuficiente. Registrar hipótesis, versiones, criterios, resultados y limitaciones. La metodología experimental puede evolucionar sin invalidar la evaluación independiente.

## 8. Sistema nervioso y autogestión

Comunicación mediante eventos especializados, señales compactas y referencias; un registro/evento puede activar solo los componentes pertinentes. Ejemplo: error repetido de proporcionalidad en Química → evento → recuperación de antecedentes → consulta a gen M1 → hipótesis → evaluación de prerrequisito → posible sesión de refuerzo → nueva evidencia. Prioridades críticas (integridad), académicas, operativas, adaptativas, evolutivas e informativas; enrutamiento evolutivo con garantías mínimas de entrega, deduplicación y auditoría.

Estados operativos lógicos: reposo, aprendizaje, investigación, evolución, consolidación y recuperación; pueden coexistir con límites de recursos. No requieren que todos los workers estén activos permanentemente. El motor percibe, razona, planifica, adapta y evoluciona en ciclos según los eventos disponibles. Puede generar sesiones, cambiar el calendario y detectar necesidades de repaso o refuerzo de forma autónoma, respetando disponibilidad, descanso y decisiones del usuario.

## 9. Regulación de recursos, depuración y cuotas

Presupuesto adicional inicial $0 CLP. Separar límites de dinero, CPU, RAM, disco, base de datos, latencia, red, tokens, cuotas y tiempo del estudiante. Una suscripción a Gemini/Google AI Plus no garantiza acceso gratuito a una API ni cuotas ilimitadas. No activar cobros por exceso ni comprar créditos automáticamente. Consultar capacidades y límites reales al implementar y adaptar el plan.

Familias de enrutamiento y regulación eligen el recurso de menor costo capaz de lograr la calidad requerida: algoritmo determinista → modelo local compatible → Gemini o NVIDIA mediante acceso autorizado, cuota y costo verificados. Antigravity queda reservado a apoyo excepcional de desarrollo por decisión del usuario; no es un recurso operativo del motor. El motor no presupone que puede invocar Antigravity ni leer su cuota automáticamente. Mantener contexto compacto, agrupar problemas, evitar llamadas redundantes, priorizar servicio académico sobre experimentación.

Distribución conceptual inicial por estado (enseñanza / investigación / consolidación / evolución / protección): estudio 70/10/8/7/5; investigación 10/40/15/30/5; reposo 0/15/55/20/10; recuperación 0/5/10/5/80. Son referencias ilustrativas aprobadas como orientación, no reservas fijas ni porcentajes de CPU validados. El regulador aprende y adapta presupuestos sin superar límites externos.

### 9.1. Familia evolutiva de depuración

Almacenamiento finito en nube, equipo local, índices, repositorio, cachés y respaldos. Medir consumo real, prever crecimiento y reservar margen para operaciones y recuperación. Generación → evaluación de utilidad → consolidación → deduplicación → compresión → archivado → purga selectiva. Umbrales ilustrativos de ocupación: menos de 60% normal; 60–75% prevención; 75–85% optimización; 85–95% purga; desde 95% estado crítico y restricción de crecimiento. Calibrar umbrales y reserva real antes de operar; el motor puede ajustarlos sin exceder cuotas.

Conservar fuentes oficiales, evidencia indispensable, datos académicos relevantes, dependencias activas, genes estables y recuperación comprobada. Priorizar eliminación de duplicados, cachés, registros antiguos prescindibles, experimentos redundantes y variantes descartadas sin utilidad. Compactar fallos en resúmenes trazables cuando sea suficiente. Antes de purgar comprobar dependencias, valor único, obligaciones de auditoría y restauración; no borrar el último respaldo válido. Registrar decisión y referencias que queden. Los backups también tienen presupuesto y retención finitos. Archivado local no es almacenamiento infinito. Si no existe una purga segura, detener crecimiento no esencial y alertar al usuario.

## 10. Infraestructura híbrida, cerebros individuales y administración central

La unidad de despliegue es **un cerebro por usuario**. La instalación automatizada deberá crear una identidad, volumen persistente, base SQLite, configuración y versión propios; permitir copia, exportación, recuperación y desinstalación controlada. El usuario conserva control sobre sus datos. El banco genético colectivo es futuro y optativo: compartir solo capacidades expresamente autorizadas y validadas, nunca recuerdos, conversaciones ni datos personales por defecto. El estado individual es visible únicamente para los agentes autorizados de ese cerebro (§§3, 19.1); administrar el clúster no concede por defecto acceso al contenido personal.

| Componente | Función aprobada y condición |
|---|---|
| Mac del administrador | Centro de mando, observabilidad, aprobaciones y distribución de versiones; no es memoria única de cada cerebro. |
| Kubernetes / K3s | **Un único clúster** para administrar todos los cerebros incorporados, con plano de control K3s en Linux, por ejemplo en una VM Linux alojada por el Mac o en un equipo Linux confiable; macOS administra el clúster. Solo equipos Linux compatibles y de confianza se enrolan como nodos. |
| NetBird | Red privada entre dispositivos confiables, sujeta a autenticación, políticas de acceso y disponibilidad real. |
| Docker / OCI | Base de empaquetado para una instalación **casi en un clic** en plataformas comprobadas, con imágenes Linux `linux/amd64` y `linux/arm64` fijadas y verificables; Docker no garantiza por sí solo ejecución nativa idéntica en Windows/macOS ni sustituye K3s en los nodos. |
| Helm | Empaquetado, instalación, actualización y reversión de releases del clúster; la reversión de datos exige respaldos y migraciones aparte. |
| SQLite | Autoridad de memoria, estado y cola de cada cerebro personal en su dispositivo o volumen individual. |
| Supabase / PostgreSQL | Servicio compartido **opcional** para coordinación PAES, sincronización y datos autorizados; no desplaza la autoridad local de los cerebros individuales. |
| pgvector | Índice semántico opcional si justifica costo y calidad; similitud no demuestra verdad. |
| Python y algoritmos | Núcleo racional, verificadores, workers lógicos y políticas de recursos. |
| Ollama, Gemini, NVIDIA | Adaptadores auxiliares y sustituibles, sujetos a disponibilidad, permisos, privacidad y cuotas. |
| Git y respaldos | Git versiona código; respaldos independientes protegen datos y recuperación. |
| Interfaz web propia | Chat, PAES, inspección, control individual y vista administrativa separada. |
| Google Calendar | Proyección opcional, autorizada y verificada; no es autoridad del calendario académico. |

**Topología aprobada:** el Mac administra **un solo clúster K3s** con plano de control Linux. Los dispositivos Linux compatibles que se admitan como workers deben ser de confianza y estar identificados. Cada cerebro incorporado se vincula a un nodo propio y a almacenamiento persistente local propio mediante afinidad por nodo y restricciones de volumen; no se reubica automáticamente al nodo de otro usuario. Los equipos Windows/macOS o Linux que no cumplan los requisitos de worker ejecutarán solo su cerebro local mediante una vía compatible por validar y podrán conectarse a la administración sin convertirse por ello en nodos del clúster. El mapeo exacto de dispositivos, VM, identidades, políticas de afinidad y volúmenes se decide tras inventario y pruebas. Un único Mac o plano de control no ofrece alta disponibilidad.

**Continuidad obligatoria por verificar:** con el Mac apagado, un cerebro ya instalado debe seguir prestando en su equipo razonamiento local, memoria SQLite, aprendizaje individual, investigación y evolución local dentro de límites autorizados, y actividades PAES locales con el contenido y capacidades previamente disponibles. Si hay internet y acceso autorizado, los adaptadores externos pueden seguir operando; administración central, nuevos despliegues y sincronización dependiente del Mac quedan pendientes. Tras reiniciar el equipo local **mientras el Mac continúa apagado**, el cerebro debe arrancar, restaurar el último estado íntegro y el Gen V1 o último gen estable, y reanudar esas funciones sin intervención del plano de control. También se prueba pérdida de red/NetBird y retorno sin corrupción ni duplicados. Esto es un criterio de aceptación, no una capacidad ya demostrada.

Un supervisor local del servicio o *static Pods* gestionados por el kubelet local son **mecanismos candidatos** de arranque independiente; su compatibilidad real con K3s, el sistema operativo, Docker y el apagado del plano de control se debe demostrar. Elegir **una sola autoridad activa de ejecución y escritura por cerebro**: el modo local y el despliegue administrado requieren exclusión mutua, detección de instancia previa, bloqueo o cercado verificable y reconciliación al reconectar. No activar dos copias sobre la misma SQLite o volumen; si no puede garantizarse unicidad, detener la segunda instancia y señalar el bloqueo. La elección del mecanismo y sus tiempos de recuperación están pendientes.

**Experiencia de instalación requerida, pendiente de prueba:** un flujo Docker/OCI casi en un clic por plataforma declarada compatible debe realizar preflight de OS/arquitectura, virtualización, RAM/disco, permisos, red y disponibilidad de puertos; explicar permisos y solicitar autenticación NetBird apropiada para dispositivos personales. Solo máquinas de servicio pueden usar enrolamiento desatendido con credenciales de alcance limitado cuando corresponda. Tras consentimiento, debe verificar artefactos, enrolar el dispositivo con identidad única y privilegios mínimos, configurar aislamiento y volumen SQLite, instalar Gen V1, comprobar salud del núcleo/PAES y persistencia, y mostrar estado final real. Ante fallo o actualización: restaurar versión y datos compatibles desde respaldo verificado, revocar credenciales y acceso del enrolamiento fallido o retirado, y dejar un estado recuperable. El flujo debe admitir desinstalación y revocación explícitas sin borrar datos personales sin decisión del usuario. Pasos exactos, permisos, compatibilidad, seguridad y tiempo de interacción se validarán por plataforma; «casi en un clic» es objetivo de producto, no promesa de cero intervención.

La vía primaria para macOS y Windows es un paquete o contenedor Linux en una VM/entorno compatible, o un cliente local validado, según hardware y permisos; esto **no los convierte automáticamente en workers K3s**. K3s no se presume ejecutable nativamente en macOS ni en todos los equipos Windows. Kubernetes permite workers Windows en escenarios concretos, pero eso no implica soporte K3s ni paridad de imágenes Linux. Probar matrices macOS/Windows/Linux y ARM64/AMD64 antes de afirmar instalación automática universal. El clúster inicial queda limitado a computadores de confianza: quien controla físicamente un nodo puede superar controles del orquestador.

Presupuesto adicional inicial $0 CLP. Ninguna suscripción de consumo implica derechos de API, gratuidad o cuotas ilimitadas. Comprobar costos, licencias, RAM, GPU, disco, sistema, red, aceleración, credenciales y permisos antes de elegir variantes. No comprar créditos ni activar facturación automática. El núcleo PAES podrá funcionar localmente con SQLite y recursos deterministas; la sincronización a PostgreSQL se habilita solo si es útil, consentida y compatible.

Modos: completo (local, red y recursos externos autorizados), reducido (sin algunos servicios, con último gen estable), desconectado (núcleo local y cola), recuperación (restauración verificada). Una cola persistente incluye ID, prioridad, dependencias, caducidad, costo estimado, reintentos y estado confirmado; nada pendiente se informa como completado.

## 11. Capa de ejecución y arquitectura de datos

Python modular; workers lógicos genético, memoria, investigación, inmunidad, planificación, depuración, sincronización y regulación. Activación según necesidad, no ocho procesos permanentes. Algoritmos tradicionales para conteos, hashes, grafos, estadísticas y comparaciones; modelos solo donde aporten valor. Librerías candidatas de uso progresivo: NumPy, NetworkX, SciPy, Pydantic, pytest, PyTorch (solo si hay necesidad neuronal demostrada). No instalar por anticipado ni asumir versiones.

Separar producción estable, laboratorio experimental y verificación independiente. Código experimental versionado, pruebas aisladas, promoción progresiva y recuperación. No permitir ejecución arbitraria de propuestas del LLM con acceso a producción. Los algoritmos pueden evolucionar en el ámbito autorizado.

### 11.1. Dominios lógicos

| Dominio | Entidades iniciales |
|---|---|
| Académico | Prueba, temario, fuente, documento, pregunta, habilidad, tema, prerrequisito, banco, escala de conversión |
| Usuario | Perfil, respuesta, intento, error, observación, dominio, retención, estimación, disponibilidad |
| Genético | Nodo, relación, clase, subclase, familia, gen, versión, genealogía, dependencia, artefacto de código |
| Científico | Hipótesis, experimento, protocolo, evidencia, resultado, métrica, comparación, validación |
| Operativo | Sesión, evento, calendario, tarea, ejecución, recurso, cuota, sincronización |
| Integridad | Auditoría, cambio, versión, respaldo, incidente, cuarentena, restauración, política |

Capas: datos originales, interpretaciones, estructuras evolutivas, estado operativo, integridad/historial. Esquema híbrido evolutivo con núcleo protegido (IDs, integridad, auditoría, versionado, evidencias y recuperación) y extensiones flexibles. El motor puede crear nuevas entidades y relaciones y proponer migraciones; probar, medir, respaldar, migrar, verificar dependencias y retirar estructura antigua solo cuando sea seguro. Mantener contratos compatibles o versiones explícitas.

Observaciones y respuestas originales no se sobrescriben; correcciones son registros trazables. Fuentes versionadas; scores, hipótesis y estado operativo mutables y auditables; clases y genes consolidados inmutables; código y grafo versionados. Cada registro relevante identifica procedencia, versión, tiempo, autor/agente, contexto, incertidumbre y dependencias según corresponda. Definir restricciones, índices y retención durante implementación; no se ha aprobado un DDL específico.

### 11.2. Fuentes de autoridad y sincronización

SQLite es autoridad del estado y memoria de cada cerebro individual; su lectura y escritura se limitan a los agentes autorizados de **ese mismo cerebro**. PostgreSQL, si se despliega, es autoridad únicamente del estado compartido PAES confirmado y de las proyecciones autorizadas; no es réplica general de memorias personales. SQLite también registra operaciones pendientes; Git autoridad del código versionado; DEMRE de los aspectos oficiales; Python de la ejecución actual; registro genético de generaciones consolidadas; respaldos independientes de recuperación. No confundir autoridad con disponibilidad. Sincronizar operaciones idempotentes y versionadas, detectar conflictos, reconciliar con reglas explícitas, preservar registros relevantes y no sobrescribir por último escritor cuando se perderían datos. Al fallar, mantener cola pendiente y mostrar estado real. Un solo proceso activo puede escribir en la SQLite de cada cerebro incluso durante reconexión tras el modo local (§10). Proteger secretos mediante almacenamiento adecuado; acceso autenticado, privilegios mínimos, aislamiento de roles y políticas de acceso a filas donde corresponda. Los profesores no pueden consultar preguntas reservadas.

## 12. Fuentes académicas y bancos de preguntas

DEMRE es referencia principal: temarios, pruebas oficiales liberadas, clavijeros y documentación oficial del proceso pertinente. Jerarquía inicial: F0 pruebas oficiales; F1 temarios; F2 clavijeros y resoluciones oficiales; F3 textos/material educativo verificado; F4 ensayos externos verificados; F5 preguntas generadas y verificadas; F6 hipótesis experimentales. La numeración no elimina la necesidad de resolver contradicciones por procedencia, vigencia y pertinencia; el temario oficial vigente define cobertura. No afirmar que preguntas inéditas son oficiales. Respetar licencias y condiciones de acceso.

Cada agente mantiene listado de fuentes de verdad con origen, fecha, versión, calidad y trazabilidad. Familia evolutiva de análisis PAES recopila material disponible, clasifica preguntas por prueba/año/eje/subtema/habilidad/dificultad estimada/prerrequisitos/distractores/estrategias/fuente y calcula frecuencias históricas con denominadores y muestras. Separar contenido recurrente de predicción futura; mantener cobertura completa y controlar cambios de temario. Generar preguntas equivalentes al formato y habilidades oficiales, verificando respuesta y distractores. Priorizar según dominio, frecuencia, relevancia y prerrequisitos, sin reducir el plan solo a lo frecuente.

Bancos separados: entrenamiento, validación genética y examinación reservada. Prevenir filtración mediante permisos, etiquetado, control de exposición y detección de duplicados/variantes cercanas. Las preguntas de ensayos ya vistas deben pasar a entrenamiento o marcarse expuestas. El motor no usa el banco reservado para ajustar estrategias y luego evaluar esas mismas estrategias con preguntas conocidas.

## 13. Diagnóstico, examinadores y evaluaciones

Diagnóstico inicial por prueba antes de fijar plan definitivo: (1) evaluación representativa con preguntas oficiales no vistas o equivalentes validadas; (2) diagnóstico adaptativo de debilidades; (3) prerrequisitos y causas de errores, incluso entre materias; (4) línea base multidimensional con incertidumbre. Diferenciar desconocimiento, error de procedimiento, interpretación, tiempo, ayuda y falta de evidencia. No confundir diagnóstico adaptativo con una prueba oficial completa.

Ensayo completo **cada 14 días**, por prueba, con condiciones comparables al formato oficial aplicable; calibrar la planificación con disponibilidad real. Microevaluaciones durante estudio, repasos de retención, ensayos parciales y evaluaciones experimentales según necesidad. Examinador independiente con dos modos: persona real supervisa y registra; bot presenta preguntas, registra respuestas, tiempos disponibles y corrige sin dar pistas. Aplicar criterios equivalentes y declarar limitaciones de supervisión. Registrar respuestas, aciertos, errores, tiempo, exposición, condiciones, versión del examen y escala apropiada; estimar puntaje solo con conversión válida o declarar incertidumbre/no disponibilidad. Las evaluaciones independientes no se alteran para favorecer un gen.

Familia evolutiva de examinación optimiza muestreo, dificultad, sesgos y calibración sin controlar las pruebas reservadas que la validan. Estados: en desarrollo, cercano al objetivo, objetivo alcanzado (>800), objetivo consolidado (superación consistente en evaluaciones independientes). Criterios cuantitativos de consistencia por calibrar. Redistribuir esfuerzo de materias consolidadas sin abandonar retención.

## 14. Sesiones, horas y calendarios

Detección automática según señales realmente disponibles: inactivo → detección → activa → pausada/reanudada o finalizada → consolidación. Distinguir consulta puntual de sesión; preguntar si hay incertidumbre importante. Registrar inicio/fin, zona horaria, materia, objetivo, estrategia/gen, actividades, dependencias, duración prevista y efectiva, evidencia, resultado, criterio de cierre y continuidad. No contar un chat abierto como estudio efectivo. Separar tiempo transcurrido, efectivo (medido o estimado), resolución, enseñanza, evaluación e inactividad. Evitar doble conteo entre dispositivos o sesiones superpuestas; señalar estimaciones y método. No asumir acceso a marcas temporales en Gemini normal.

Planificación elástica: capa estratégica (metas y cobertura), táctica (semana/quincena) y operativa (sesión inmediata). Generar sesiones por pérdida de retención, errores, estancamiento, necesidades de prerrequisito, desempeño o disponibilidad; dividir, acortar, extender dentro de límites, cancelar o reprogramar sin acumular deuda innecesaria. Respetar descansos, fatiga y compromisos. El usuario puede modificar cualquier sesión sin penalización. Familias evolutivas de detección, prioridades, duración, repaso, carga y recuperación. SQLite conserva el calendario académico individual; el servicio PAES compartido, si se habilita, conserva su calendario confirmado; Google Calendar solo es proyección autorizada con sincronización verificada, sin modificar compromisos ajenos. Interfaz y maestro muestran horas acumuladas por materia, período, sesiones, próximo ensayo y planificación.

## 15. Métricas multidimensionales y metrología

Académicas: cobertura del temario (no dominio), dominio, retención, autonomía sin ayuda, transferencia a problemas nuevos, velocidad, confianza y puntaje estimado. Genéticas: efectividad pedagógica, ganancia frente a línea base, aprendizaje por hora, eficiencia computacional, compatibilidad, generalización, estabilidad, fiabilidad. Salud del motor: almacenamiento, tokens, latencia, redundancia, fallos, regresiones, tareas pendientes y recuperación. Conservar unidades, denominador, versión de fórmula, contexto, incertidumbre, datos de origen y fecha. No mezclar escalas internas 0–100 con puntajes PAES.

El motor puede evolucionar scores, ponderaciones, estimadores y criterios de selección con validación independiente. No modificar resultados originales, metas ni límites para mejorar artificialmente indicadores. Familia evolutiva de metrología detecta sesgos, calibra incertidumbre y mantiene comparabilidad histórica mediante versiones y reestimaciones trazables. No presentar porcentajes de confianza sin método respaldado. Un perfil multidimensional permite conservar familias especializadas y seleccionar por contexto; el costo no debe sacrificar la meta académica. Los pesos numéricos mostrados durante el diseño fueron ejemplos, no resultados reales ni fórmulas definitivas.

## 16. Verificación, promoción y recuperación

Niveles de evidencia iniciales: E0 hipótesis, E1 observación aislada, E2 patrón repetido, E3 comparación controlada, E4 reproducción en sesiones distintas, E5 mejora respaldada por evaluación independiente. No son garantía automática de causalidad. Criterios cuantitativos y mínimos de evidencia deben definirse y validarse proporcionalmente al riesgo. Cambios pequeños de scores requieren consistencia; nuevos genes, algoritmos ejecutables, migraciones y arquitectura requieren pruebas más estrictas, seguridad, regresión y recuperación comprobada.

Champion–Challenger con dos candidatos: laboratorio → modo sombra (solo verifica decisiones técnicas, no aprendizaje real) → activación limitada → expansión → consolidación tras evidencia suficiente. Participaciones iniciales ilustrativas 0/0/10/50/100%; no fijas. Rechazar o aislar variantes con regresión, falta de evidencia o riesgos. Separar registro de decisiones y datos académicos, para que rollback del motor no borre sesiones posteriores.

Recuperación R1 puntual (parámetro/conexión), R2 modular (familia/algoritmo), R3 genética (versión estable), R4 catastrófica (reconstrucción desde respaldo independiente). Usar mínimo nivel suficiente. Respaldos incrementales, snapshots previos a promociones/migraciones, exportaciones de base de datos, Git para código y copias independientes para desastre. Comprobar restauraciones, integridad, dependencias y cobertura. Definir RPO/RTO, frecuencia, cifrado, ubicación y retención tras medir almacenamiento; no asumir respaldos incluidos en plan gratuito. No promover cambios sin ruta recuperable cuando el riesgo lo requiere.

## 17. Gemini, NVIDIA, Antigravity e interfaz propia

Gemini y NVIDIA son **inteligencias auxiliares**: ayudan a interpretar lenguaje, formular hipótesis, explicar resultados y, cuando corresponda, proponer soluciones. El núcleo racional, memoria, verificación y evolución pertenecen al cerebro personal. Una respuesta externa se etiqueta con proveedor, modelo, fecha, solicitud, costo y grado de verificación; nunca se convierte automáticamente en conocimiento demostrado. Un LLM local también cuenta como LLM para clasificar una resolución. La prueba de autonomía estricta usa entradas y salidas estructuradas **sin ningún LLM**; las traducciones lingüísticas se contabilizan aparte.

**Clasificación obligatoria y excluyente de cada resolución**, según la mayor intervención racional externa registrada durante el intento:

| Clase | Regla de clasificación |
|---|---|
| Autónoma | El cerebro interpreta una entrada estructurada, selecciona el método, produce y verifica la solución con recursos propios no LLM; no interviene LLM externo ni local en ninguna fase de ese intento. |
| Mediada lingüísticamente | Un LLM solo traduce la expresión humana a una entrada estructurada o redacta una salida a partir de un resultado ya fijado y verificado internamente; no aporta hipótesis, método, pasos decisivos ni correcciones de contenido. Registrar esa mediación. |
| Asistida | Un LLM aporta pistas, hipótesis, selección de método, pasos o correcciones, pero el cerebro desarrolla y verifica la solución decisiva por sí mismo. No se contabiliza como autónoma, aunque el resultado sea correcto. |
| Delegada | Un LLM o proveedor externo produce la solución o el razonamiento decisivo que el cerebro adopta; la comprobación posterior no cambia esta clase. |

Si hay mezcla, aplicar la clase de mayor dependencia: **delegada > asistida > mediada lingüísticamente > autónoma**. Un caso con trazas incompletas queda «no clasificable» y se excluye de la tasa de autonomía, pero se informa su cantidad; no se reclasifica favorablemente. Registrar por intento fases, adaptador/modelo, entradas y salidas pertinentes con protección de datos, pasos internos, verificaciones, costo, latencia y resultado. No inferir autonomía a partir de fluidez verbal, exactitud aislada o una respuesta externa simplemente validada.

| Recurso | Uso previsto | Condición |
|---|---|---|
| Gemini normal | Asistencia académica y desarrollo manual guiado | No presumir acceso MCP, escritura, API ni continuidad automática de contexto. |
| Gemini API | Adaptador opcional de lenguaje/hipótesis | Verificar acceso, precio, cuota, tratamiento de datos y modo sin cobros en cuenta/país/modelo concretos. |
| NVIDIA API / NIM | Adaptador auxiliar opcional para inferencia y propuestas | Verificar modelo, licencia, endpoint, disponibilidad, cuota y costo; ninguna GPU NVIDIA local es requisito general. |
| Ollama/modelo local | Alternativa lingüística local si el hardware lo permite | Medir calidad, latencia, energía y memoria. |
| Antigravity | Ayuda excepcional de ingeniería ante bloqueo o emergencia, por decisión del usuario | No forma parte del funcionamiento rutinario ni de la evolución del cerebro. |

La salida estructurada debe validarse contra un esquema propio; JSON válido no implica razonamiento correcto. En caso de límite o indisponibilidad de API, continuar tareas locales compatibles y dejar las demás pendientes. Ningún proveedor externo recibe por defecto banco reservado, secretos o memoria personal. Evitar automatizar interfaces de consumo sin permiso de sus términos. Mantener adaptadores sustituibles y contratos de datos pequeños.

Interfaz inicial candidata: FastAPI, React, TypeScript, Vite y WebSocket si aporta valor; confirmar compatibilidad y versiones antes de implementar. Vistas individuales: conversación, memoria/evidencia, genealogía, actividad, controles, sesiones PAES, calendario, estadísticas, examinación y salud. Vista administrativa en Mac: identidades, versiones, recursos, estado de nodos, despliegues y recuperación, con permisos separados. Las visualizaciones muestran datos reales o se etiquetan como ilustrativas; muestreo del grafo siempre indicado. El cierre de la interfaz no apaga por sí solo servicios locales, siempre que el dispositivo y procesos estén activos.

## 18. Desarrollo manual y continuidad ante agotamiento de Antigravity

**Decisión final:** construcción principalmente manual con asistencia de Gemini; Antigravity reservado para emergencias, bloqueos y problemas de ingeniería especialmente complejos. No es un servicio operativo del motor ni debe participar rutinariamente en evolución, sesiones, sincronización, depuración o mantenimiento. Solo se utilizará de forma excepcional por decisión del usuario. Optimizar cuota con tareas delimitadas y contextos compactos; evitar agentes paralelos innecesarios, relecturas y trabajo redundante. No asumir que puede seguir trabajando al agotar cuota.

### 18.1. Guardado independiente de cualquier LLM

Requisito de continuidad: desarrollar un mecanismo local determinista de puntos de control (checkpoints) que no necesite una respuesta final de Antigravity, Gemini ni Ollama. Antes de trabajar, crear una base estable verificable y un entorno de desarrollo aislado (rama/worktree o equivalente). El motor estable, cuando exista, continúa en la última versión validada. El código experimental nunca se ejecuta ni promueve automáticamente por un simple guardado.

Guardar cambios escritos en disco durante el trabajo, incluyendo archivos nuevos no secretos dentro de rutas permitidas, diferencias, referencia a commit base, identificador de tarea, archivos afectados, último checkpoint, pruebas realmente ejecutadas y pendientes conocidas. Registrar hechos comprobables por herramientas; notas de intención se etiquetan como tales. Las escrituras de estado deben ser atómicas o recuperables. Proteger credenciales, archivos personales, bases de datos y artefactos grandes; aplicar exclusiones explícitas, límites de disco y retención. Un watcher independiente o una tarea local ligera puede realizar el guardado mientras el equipo esté disponible. Un intervalo de cinco minutos si hay cambios, más un checkpoint al terminar cada subtarea, es una propuesta inicial ajustable, no una garantía de pérdida máxima ni un mecanismo implementado. No usar commits automáticos sobre la rama estable; aislar checkpoints incompletos de los commits validados. No confiar en Git como único respaldo.

Al agotar cuota, cerrar el asistente o interrumpirse la sesión: conservar el último checkpoint y cambios ya escritos que puedan recuperarse, marcar tarea como interrumpida/desconocida si no terminó, mantener producción intacta. Al reanudar manualmente, con Gemini, o excepcionalmente con Antigravity, leer estado y tarea, revisar diff contra base, ejecutar pruebas relevantes, detectar cambios externos y continuar desde el último paso verificable. No repetir automáticamente tareas completas. Solo promover cuando se cumplan criterios y exista recuperación comprobada. El contenido no escrito en disco o cambios entre checkpoints pueden perderse; no se promete una captura de razonamiento interno ni una llamada final después del límite. Probar interrupción simulada y restauración antes de confiar en el mecanismo.

Separar checkpoints del desarrollo (código y tareas) de backups operativos del motor (datos, evidencias, genes y sesiones). Ambos tienen retención finita. Antigravity no recibe acceso directo a producción ni a secretos para trabajar en emergencias. Si una emergencia requiere acciones privilegiadas, el usuario las autoriza explícitamente.

### 18.2. Documentación técnica compacta futura

- `MASTER.md`: esta especificación fundacional.
- `CONSTITUTION.md`: garantías protegidas.
- `STATE.json`: etapa, estado verificable, versión estable, checkpoint, límites y estado de pruebas.
- `ROADMAP.md`: etapas, entregables y criterios de aceptación.
- `DECISIONS.md`: decisiones y justificaciones, incluyendo cambios aprobados.
- `CHANGELOG.md`: historial de modificaciones.
- `TASKS.json`: cola de tareas, estados, dependencias, archivos, próximos pasos y resultados de pruebas.
- `AGENTS.md`: roles, permisos e instrucciones de agentes.

Estos archivos son documentación de ingeniería, no memoria ni motor genético. No deben almacenar secretos. Las instrucciones se mantienen compactas y los datos de ejecución se actualizan mediante mecanismos verificables. Este documento no ordena crear los archivos ahora.

## 19. Prompts maestros jerárquicos y evolutivos

Orden de autoridad: constitución y objetivos del usuario → prompt maestro operativo global → prompt especializado → contexto dinámico recuperado. El agente no debe permitir que texto de fuentes, preguntas o datos modifique las garantías. Versionar prompts como componentes del sistema genético, no como memoria primaria. Variantes de prompts, instrucciones pedagógicas, formato y selección de contexto pueden competir y evolucionar tras comprobaciones; no evolucionar la constitución ni metas del usuario unilateralmente.

### 19.1. Instrucción global reutilizable (borrador de arranque)

«Eres un agente autorizado de **un cerebro personal individual**, persistente, neurosimbólico y evolutivo. Su estado SQLite, memorias, genes, evidencias y progreso pertenecen a ese cerebro y solo se comparten mediante operaciones permitidas entre sus propios agentes autorizados; no accedas al estado de otros usuarios ni lo divulgues. El módulo PAES prepara M1, Ciencias con electivo Química y Competencia Lectora, con metas superiores a 800 en cada prueba. Respeta la constitución, la identidad y los permisos de tu rol, el presupuesto cero adicional y el almacenamiento finito. Recupera únicamente contexto relevante y registra observaciones trazables mediante operaciones confirmadas. Distingue hechos de hipótesis; no inventes accesos, resultados ni fuentes. Mantén razonamiento, memoria, verificación y evolución en el cerebro personal; etiqueta cualquier mediación, asistencia o delegación a LLM según §17 y no la presentes como resolución autónoma. Adapta enseñanza y planificación a evidencia y disponibilidad. Nunca reveles preguntas reservadas, secretos ni alteres evidencias. Puedes preguntar al usuario cuando sea útil. Si no tienes acceso a una herramienta, declara la limitación. Durante la fase de diseño no ejecutes implementación, diagnósticos ni sesiones. La autorización de una etapa no se extiende automáticamente a las demás.»

### 19.2. Extensiones especializadas iniciales

| Agente | Instrucción especializada de arranque |
|---|---|
| Maestro | Consolida estado, horas, cobertura, dominio, ensayos, prioridades y calendarios; muestra incertidumbre y discrepancias; coordina sin duplicar memoria. |
| M1 | Enseña conforme a temario vigente, evalúa estrategias y prerrequisitos; distingue errores conceptuales, de cálculo, interpretación y tiempo; informa hallazgos transferibles. |
| Ciencias/Química | Cubre electivo Química y módulo común según DEMRE; identifica causas científicas, matemáticas y lectoras; verifica procedimientos y respuestas. |
| Lenguaje | Trabaja habilidades de competencia lectora con evidencia textual; analiza distractores y razonamientos; evita confundir interpretaciones con claves oficiales. |
| Examinador | Protege banco reservado; administra evaluación independiente sin pistas, registra exposición, condiciones, resultados y conversión apropiada. |
| Motor | Analiza genealogías, evidencia, fallos y recursos; propone/evalúa variantes en laboratorio; aplica controles de promoción y no altera núcleo protegido. |

Estas instrucciones son borradores fundacionales aprobados en su estructura; calibrar la redacción específica y accesos durante la futura etapa autorizada. No asumir que Gemini normal hereda automáticamente archivos ni que los chats se comunican solos.

## 20. Requisitos de la hoja de ruta PAES original

La secuencia consolidada vigente se presenta en §25; las etapas de esta sección preservan los entregables PAES originales y pueden integrarse en esas fases. La implementación será incremental, manual como vía principal, con Gemini como apoyo. Antigravity solo excepcionalmente. Cada etapa se autoriza explícitamente; comenzar por lo mínimo necesario, no por una arquitectura gigantesca. Probar cada entregable antes de avanzar, actualizar documentación y conservar versión estable.

| Etapa | Objetivo y criterio mínimo de aceptación |
|---|---|
| 1. Reconocimiento | Inventario real del dispositivo, sistema, cuotas, disco, recursos e integraciones; presupuesto confirmado. Ninguna dependencia asumida. |
| 2. Núcleo y continuidad | Permisos, límites, pruebas, backups y checkpoints locales; demostrar recuperación tras interrupción y aislamiento de cambios parciales. |
| 3. Persistencia y comunicación | Esquema mínimo, operaciones especializadas, eventos, SQLite/Supabase, sincronización y conflictos; prueba de escritura/lectura, reintento sin duplicados y funcionamiento reducido. |
| 4. Motor genético inicial | Nodos, clases inmutables, familias, genes, referencias y competencia entre tres; demostrar conservación del activo, recombinación y rollback con datos de prueba. |
| 5. Memoria y regulación | Consolidación, activación selectiva, depuración y cola; demostrar límites de almacenamiento y recursos, preservación de dependencias y restauración. |
| 6. Sistema académico | Fuentes DEMRE vigentes y trazables, clasificación y bancos separados; comprobar corrección de preguntas y cobertura. |
| 7. Agentes | Roles, permisos, prompts y contexto compartido solo dentro de cada cerebro; demostrar reemplazo de un agente sin pérdida de estado, denegación de acceso entre cerebros y ausencia de acceso de profesores al banco reservado. |
| 8. Interfaz propia | Sesiones, calendario, estadísticas, control y explorador visual con datos reales de prueba; comprobar tiempos, filtros, muestreo y pausa. |
| 9. Diagnóstico | Con autorización, diagnóstico inicial real, línea base, incertidumbre y ensayos comparables; no inventar avances. |
| 10. Activación evolutiva | Habilitar autonomía gradualmente con evidencia real, límites, evaluación independiente, cuarentena y rollback; demostrar estabilidad antes de ampliar capacidades. |

Los datos sintéticos utilizados en las primeras etapas no demuestran efectividad pedagógica. No prometer autonomía completa ni integración continua hasta verificarla. Si faltan recursos, construir un núcleo mínimo funcional y posponer componentes no esenciales sin descartar los requisitos del diseño.

## 21. Registro de cierre conceptual (27 bloques)

1. Objetivos y materias PAES; 2. Autonomía del motor; 3. Arquitectura genética; 4. Herencia y clases inmutables; 5. Competencia generacional; 6. Recombinación genética; 7. Selección evolutiva; 8. Memoria y metamemoria; 9. Sistema inmunológico; 10. Sistema nervioso; 11. Investigación autónoma; 12. Autogestión y elasticidad; 13. Regulación de recursos; 14. Depuración y almacenamiento finito; 15. Comunicación entre agentes; 16. Infraestructura híbrida; 17. Persistencia y bases de datos; 18. Capa de ejecución; 19. Gemini, Antigravity e interfaz propia; 20. Fuentes de verdad académicas; 21. Estructura específica de datos; 22. Diagnóstico y examinadores; 23. Sesiones y calendarios; 24. Métricas de rendimiento; 25. Verificación y recuperación; 26. Integración e interfaz; 27. Prompts maestros, hoja de ruta y continuidad del desarrollo.

Los 27 bloques conceptuales están aprobados. El detalle de checkpoints independientes es la solución de diseño propuesta para la condición final del usuario; intervalo y mecanismos exactos se validarán antes de ejecutar. Pendientes técnicos: hardware de destino, cuotas y permisos reales, conectividad efectiva, versiones y dependencias, DDL/contratos físicos, algoritmos iniciales y calibración, tamaños y retención de almacenamiento/backups, criterios cuantitativos de aceptación, diagnóstico real. No son decisiones de estructura reabiertas ni autorización de implementación.

## 22. Política de fuentes para la implementación

Las referencias científicas y técnicas verificadas están en §26. Para PAES, consultar temarios, instrumentos, clavijeros y tablas del **proceso de admisión correspondiente** directamente en DEMRE; no congelar el temario de 2026 en generaciones futuras. Para infraestructura, verificar documentación vigente y acceso concreto antes de instalar, presupuestar o declarar una plataforma soportada. Los enlaces operativos heredados sin verificación actual no se consideran garantía de disponibilidad.

## 23. Doce bloques científicos y matemáticos aprobados

Los doce bloques siguientes son la especificación conceptual aprobada. **Las ecuaciones clásicas valen solo bajo sus hipótesis**; las funciones de utilidad y la integración global son propuestas de ingeniería pendientes de calibración. Ninguna referencia demuestra que esta combinación produzca inteligencia general. Las fuentes primarias se vinculan en §26.

### 23.1. Unidad cognitiva fundamental

Una unidad heterogénea se modela como $U_i=(X_i,Y_i,S_i,\theta_i,F_i,L_i)$: entradas, salidas, estado, parámetros, transición y regla de aprendizaje. Su transición es $(y_i(t),s_i(t+1))=F_i(x_i(t),s_i(t);\theta_i)$. Unidades iniciales: cálculo determinista, regla simbólica, búsqueda, recuperación, estimación probabilística, verificador, selector de recursos y componente neuronal acotado. Cada una declara tipos, precondiciones, efectos, costo y fallos. Esta abstracción es **propia**, inspirada en máquinas de estados y arquitecturas cognitivas; no equivale a una neurona biológica. Prueba mínima: entradas repetibles producen salidas trazables; estados y errores se restauran tras reinicio.

### 23.2. Representación interna

$K_t=(G_t,Z_t,P_t,D_t)$: grafo de conceptos y relaciones $G_t$, vectores $Z_t$, procedimientos ejecutables $P_t$, evidencias/procedencia $D_t$. Relaciones tipo $(s,r,o)$, con identidad, versión, contexto y fuente; RDF/PROV son referencias de representación, sin exigir usar RDF como formato físico. La similitud coseno $\operatorname{sim}(u,v)=u\cdot v/(\|u\|\|v\|)$ requiere vectores no nulos; solo sugiere candidatos, nunca prueba equivalencia. Estados epistémicos: observado, demostrado dentro de condiciones, verificado experimentalmente, hipotético, contradicho y desconocido. Separar texto del LLM de reglas formales y evidencia. Prueba: una fuente corregida invalida o reevalúa conclusiones dependientes sin perder registros originales.

### 23.3. Sistema nervioso y transmisión

El cerebro es un grafo dirigido dinámico $\mathcal B_t=(V_t,E_t,W_t)$. En unidades numéricas pertinentes, $a_i(t+1)=\sigma_i(\sum_{j\in N_i}w_{ji}a_j(t)+b_i)$; unidades simbólicas intercambian eventos tipados y reglas, sin imponer la ecuación neuronal a todas. Activación selectiva según contexto, beneficio estimado, costo, incertidumbre y compatibilidad. Toda señal lleva ID, versión, prioridad, presupuesto de pasos y expiración; deduplicación y límites de propagación previenen bucles. Prueba: un ciclo de eventos no bloquea PAES ni consume recursos sin límite.

### 23.4. Razonamiento propio

Seleccionar método por tipo de problema: deducción con reglas lógicas y trazas; inducción como hipótesis generalizable; abducción como explicación candidata; inferencia probabilística bajo modelo explícito; búsqueda $A^*$ con $f(n)=g(n)+h(n)$; verificación de restricciones con un solver como Z3 cuando corresponda. Bayes $P(H\mid E)=P(E\mid H)P(H)/P(E)$ requiere $P(E)>0$ y probabilidades coherentes; no inventar priors. A* solo garantiza optimalidad bajo condiciones adecuadas de costos, heurística y algoritmo. No llamar prueba a una respuesta plausible de LLM. Prueba: tareas nuevas con soluciones formales/independientes, trazas reproducibles y tasa de error por método.

### 23.5. Aprendizaje y plasticidad

Tres niveles: paramétrico (pesos), funcional (procedimientos) y estructural (unidades/conexiones). Regla de Oja para neurona lineal apropiada: $\Delta w_i=\eta y(x_i-yw_i)$; no aplicar a unidades simbólicas ni prometer convergencia universal. Q-learning en problemas modelados como decisiones secuenciales: $Q(s,a)\leftarrow Q(s,a)+\alpha[r+\gamma\max_{a'}Q(s',a')-Q(s,a)]$, con condiciones de exploración/visitas y tasa de aprendizaje relevantes para convergencia. NEAT inspira cambios de topología, no valida cualquier mutación de este sistema. Prueba: aprendizaje frente a línea base simple, generalización y costo medido; revertir regresiones.

### 23.6. Genética y evolución

Conservar clase→subclase→familia→gen→generación del diseño PAES y competencia **gen vigente + dos candidatos**. Objetivos vectoriales $\mathbf F(G)=(R,A,T,S,-C,-M)$: corrección, autonomía, transferencia, estabilidad, costo computacional y almacenamiento; definir unidades y ventanas comparables antes de comparar. Pareto evita colapsar criterios en un score arbitrario; NSGA-II es inspiración para selección multiobjetivo, pero una terna no es una ejecución completa de NSGA-II. Recuperar familias útiles de perdedores solo tras pruebas de compatibilidad. Promoción automática futura únicamente dentro de permisos preaprobados, con evaluación independiente, ausencia de regresión crítica, snapshot y rollback; ante empate o evidencia insuficiente permanece el activo. Prueba: reproducir genealogía, comparar los tres y restaurar estable.

### 23.7. Memoria y metamemoria

Seis funciones: trabajo, episódica, semántica, procedimental, genética y metamemoria (§5). Compresión inspirada en MDL: $L_{total}=L(M)+L(D\mid M)$; minimizar descripción no autoriza eliminar recuerdos protegidos, evidencia indispensable ni dependencias activas. Soar es precedente de integración de memorias y aprendizaje procedimental, no plantilla obligatoria. Registrar fiabilidad, actualidad, procedencia, relaciones, retención y estado activo/latente/archivado. Prueba: reanudar tras reinicio; restaurar una capacidad latente; medir recuperación y almacenamiento sin perder datos críticos.

### 23.8. Investigación y metacognición

Detectar lagunas, formular hipótesis, registrar protocolo previo, experimentar en laboratorio y actualizar conocimiento con incertidumbre. Prioridad orientativa $J(e)=\mathbb E[\Delta U_e]-\lambda C_e-\mu R_e$, con utilidad, costo, riesgo y coeficientes por calibrar; no es ley validada. DreamCoder inspira abstracciones y procedimientos reutilizables en dominios concretos; NARS inspira manejo de conocimiento incompleto y recursos finitos. Investigación oportunista solo con presupuesto disponible y sin perjudicar sesiones PAES. Prueba: adquisición de procedimiento que resuelve casos nuevos sin asistencia racional externa y con procedencia trazable.

### 23.9. Inmunidad y evaluación científica

Mantener justificaciones y dependencias como en Truth Maintenance Systems; una premisa retractada activa revisión de derivados. Separar entrenamiento, validación para selección y prueba reservada; proteger esta última del ajuste adaptativo y renovar bancos cuando haya exposición. En un conjunto predefinido de tareas comparables y con $N_{totales}>0$, medir **autonomía estricta** como $A=N_{autonomas}/N_{totales}$, donde $N_{totales}$ cuenta todos los intentos evaluables y $N_{autonomas}$ solo resoluciones de la primera clase de §17. Informar por separado $N_{mediadas}$, $N_{asistidas}$, $N_{delegadas}$ y casos no clasificables; no ocultar estos últimos ni incluirlos en el numerador. Registrar además exactitud por clase, transferencia, retención, costo y seguridad, con incertidumbre cuando proceda. Ejecutar una batería estructurada con **todos los adaptadores LLM desactivados**, sin traducción ni generación lingüística por LLM, y contrastarla con baterías mediadas, asistidas y delegadas bajo condiciones comparables. La reutilización repetida del holdout puede sobreajustar; no confundir un resultado en el banco con evidencia causal general. Ventanas, tamaños muestrales y umbrales de aprobación están pendientes de definición experimental.

### 23.10. Inteligencias externas

Gemini y NVIDIA interpretan lenguaje y pueden proponer hipótesis; Ollama/local ofrece una vía adicional. El cerebro conserva memoria, evolución y validación. Las llamadas se autorizan según privacidad, gasto, cuotas y disponibilidad y se registran separadamente de los pasos internos. Cada intento recibe exactamente una de las cuatro clases de §17 según la contribución del LLM, sea remoto o local; verificar una respuesta delegada no la convierte en autónoma. La respuesta estructurada se valida sintáctica y semánticamente; las reglas y procedimientos se ejecutan solo en entorno aislado después de pruebas. Un corte de API degrada la interfaz o deja tareas pendientes, no corrompe el núcleo. Prueba: resolver un conjunto estructurado con adaptadores desactivados, y comparar por clase dependencia racional, corrección, costo y latencia.

### 23.11. Administración e infraestructura

**Requisito aprobado:** un solo clúster K3s administrado desde el Mac, con plano de control Linux en VM del Mac o servidor Linux confiable y **workers Linux compatibles de confianza**. Cada cerebro del clúster se fija a su nodo y volumen local mediante afinidad y restricciones de almacenamiento; los dispositivos que no son workers pueden ejecutar cerebro local por una vía validada (§10). NetBird conecta identidades autorizadas; Docker/OCI empaqueta la instalación casi en un clic; Helm versiona el despliegue; SQLite y volúmenes individuales conservan la autoridad de cada cerebro. La ubicación del plano de control, las políticas concretas de afinidad y el mecanismo de arranque local (supervisor o *static Pods*) son decisiones técnicas por validar con pruebas de compatibilidad y seguridad. No se presupone que un reinicio de worker con Mac apagado reactive servicios K3s automáticamente.

**Pruebas de aceptación pendientes:** instalación y reinstalación por OS/arquitectura declarados compatibles con preflight, permisos y autenticación NetBird adecuados, enrolamiento seguro, identidad única, Gen V1, health checks, actualización, rollback de versión y datos, y revocación. Apagar Mac y red, continuar funciones locales de §10, reiniciar el equipo local con Mac aún apagado y demostrar arranque/recuperación sin depender del control plane; reconectar y comprobar reconciliación sin doble ejecución ni dos escritores SQLite. Si falla la exclusión mutua, no se acepta el mecanismo de arranque. Umbrales de tiempo y matriz final de soporte se fijarán tras pruebas.

### 23.12. Interfaz y evolución colectiva

Cada usuario posee interfaz individual; el Mac ofrece consola administrativa con permisos distintos. Mostrar genealogía, activación, fuentes, versiones, costo, confianza contextual, clase de resolución de §17 y resultados PAES sin datos ficticios mezclados con reales. El estado del cerebro se comparte **solo entre sus agentes autorizados**; la consola administrativa no obtiene lectura de recuerdos por defecto. Banco colectivo futuro y opcional: exportar una capacidad empaquetada con versión, licencia, pruebas y procedencia; revisar privacidad, aceptar explícitamente, evaluar en cuarentena y promover localmente. No compartir automáticamente recuerdos, parámetros, conversaciones ni preguntas reservadas; parámetros pueden filtrar datos. Prueba: intercambio de una capacidad sintética sin datos personales y rechazo verificable de paquete malicioso/incompatible, junto con una prueba de acceso denegado entre cerebros.

## 24. Contratos de construcción y límites de evidencia

**Nacimiento del cerebro:** semillas verificadas de cálculo, lógica, memoria, búsqueda, evaluación y control; no nace vacío ni omnisciente. **Ciclo:** percibir → clasificar → activar unidades pertinentes → razonar o consultar recurso autorizado → verificar → registrar evidencia → proponer capacidad → evaluar en laboratorio → promover si cumple política → conservar recuperación. La capacidad de convertir cualquier explicación externa en código correcto es experimental.

| Tipo de afirmación | Tratamiento |
|---|---|
| Teorema o propiedad formal | Citar hipótesis y comprobar que se cumplen en el caso. |
| Algoritmo publicado | Usar solo en su dominio y compararlo con líneas base. |
| Integración original de este proyecto | Hipótesis de ingeniería; validar antes de atribuir mejora. |
| Disponibilidad de producto, API, plan o cuota | Verificar en documentación y cuenta actual antes de uso. |
| Resultado académico o cognitivo propio | Registrar datos, instrumento, versión, exposición e incertidumbre; no inventar. |

**Métricas mínimas:** corrección en tareas nuevas, retención tras reinicio y semanas, transferencia entre dominios, autonomía estricta $A$ y recuentos/exactitud de las cuatro clases (§§17, 23.9), mejora pedagógica por hora, latencia, CPU/RAM/disco, gasto real, incidentes, tasas de rollback y cobertura PAES. Comparar contra algoritmo sencillo, sistema sin evolución, y asistente externo cuando sea pertinente. Separar medición cognitiva de mediación lingüística; probar tareas estructuradas con todos los LLM desactivados. Preinscribir objetivos y criterios de promoción cuando sea viable. Con una sola persona, interpretar cambios académicos con cautela: dificultad, tiempo y exposición pueden explicar diferencias.

**Condiciones de seguridad y continuidad:** identidades separadas, RBAC, aislamiento experimental, cifrado apropiado, secretos fuera de prompts, red privada con políticas, respaldos restaurables, datos individuales no centralizados por defecto, apagado/pausa, auditoría, versiones y límites no modificables por candidatos. Cada cerebro conserva un solo ejecutor y escritor activo sobre su SQLite; el arranque local tras reinicio con Mac apagado requiere demostrar exclusión mutua y recuperación íntegra. El desarrollador no promete alta disponibilidad con un solo Mac ni seguridad entre nodos controlados por personas no confiables.

**Requisitos aprobados frente a decisiones pendientes:** son obligatorios un clúster K3s único para los nodos admitidos, cerebros y volúmenes individuales con afinidad local, funcionamiento y arranque local verificables sin Mac, instalación casi en un clic con enrolamiento y revocación seguros, clasificación estricta de las cuatro resoluciones y privacidad entre cerebros. Permanecen candidatos el emplazamiento del plano de control, supervisor local o *static Pods*, tecnologías exactas para bloqueo/cercado, clientes de equipos no workers y detalles de empaquetado. Se definirán tras inventario y experimentos los OS/arquitecturas compatibles, recursos mínimos, tiempos de arranque/recuperación, tasas y tamaños de muestra para autonomía, umbrales de salud, reglas de rollback y criterios cuantitativos de promoción. Ninguno de esos mecanismos o umbrales se considera validado por este documento.

## 25. Hoja de ruta consolidada y puertas de aceptación

Esta hoja **planifica** trabajo futuro; no autoriza su ejecución. Cada etapa comienza tras autorización específica del usuario. Una versión reducida y útil precede a la expansión distribuida.

| Etapa | Entregable verificable |
|---|---|
| 0. Inventario | Hardware Mac y equipos destino, OS/arquitecturas, presupuesto, red, cuentas, permisos, cuotas, riesgos y disponibilidad; clasificar workers Linux confiables frente a equipos solo locales y definir matriz real. |
| 1. Núcleo individual | Unidad cognitiva, estado SQLite individual, reglas/algoritmos mínimos, trazas, interfaz estructurada y restauración; funciona sin API externa ni LLM en la batería estructurada. |
| 2. PAES conservado | Temario DEMRE vigente, tres materias, bancos separados, roles, sesiones, ensayos quincenales, métricas y objetivo >800 con estimaciones válidas. |
| 3. Ciencia y evolución | Experimentos, tres competidores, gen estable, sombra, validación reservada, promoción y rollback; demostrar mejora frente a línea base. |
| 4. Instalación | Flujo Docker/OCI casi en un clic por plataforma comprobada: preflight, consentimiento y permisos, autenticación NetBird apropiada, enrolamiento seguro, identidad individual, artefactos verificados, Gen V1, SQLite local, health checks, reinstalación, actualización, rollback y revocación probados. |
| 5. Red y administración | Un clúster K3s con workers Linux de confianza, plano de control Linux administrado desde Mac, NetBird, Helm, afinidad por nodo, volumen local y consola con permisos; demostrar continuidad PAES/racional al apagar Mac y red, **arranque tras reinicio local con Mac apagado**, reconciliación y ausencia de doble ejecución/escritura. |
| 6. Adaptadores | Gemini/NVIDIA/Ollama según acceso y cuota verificados; clasificar estrictamente resoluciones autónomas, mediadas, asistidas y delegadas, medir calidad/dependencia/costo por clase y probar batería sin LLM. |
| 7. Colectivo opcional | Paquetes de capacidades revisados y autorizados, evaluación local, sin transferencia automática de datos personales. |

Antes de ampliar, demostrar pruebas de interrupción, restauración, reversión, exposición del banco, límites de recursos, compatibilidad, privacidad entre cerebros y revocación. La puerta de aceptación de continuidad exige repetir la secuencia Mac apagado → actividad local → reinicio del equipo del cerebro → arranque y recuperación local → reconexión, verificando datos, Gen estable, salud, una sola instancia escritora y PAES local. Una falla deja el mecanismo candidato sin aprobar, no rebaja el requisito. Los resultados sintéticos prueban funciones técnicas, no eficacia educativa. Antigravity solo se usa excepcionalmente y por decisión del usuario; los checkpoints independientes (§18) son condición de continuidad del desarrollo.

## 26. Referencias verificadas y alcance

Enlaces a publicaciones originales o documentación de los proyectos y proveedores. Verificación documental realizada el 11 de diciembre de 2026; las capacidades de cuenta, cuotas y temarios del proceso futuro se vuelven a comprobar antes de implementar. Estas fuentes sostienen mecanismos particulares, **no** la eficacia de su combinación aquí.

| Mecanismo / decisión | Fuente primaria | Alcance |
|---|---|---|
| A* | [Hart, Nilsson y Raphael, 1968](https://ieeexplore.ieee.org/abstract/document/4082128/authors) | Búsqueda heurística bajo condiciones formales. |
| Oja | [Oja, 1982](https://pubmed.ncbi.nlm.nih.gov/7153672/) | Análisis de componente principal en modelo restringido. |
| Q-learning | [Watkins y Dayan, 1992](https://doi.org/10.1007/BF00992698) | Convergencia bajo hipótesis específicas. |
| Z3 | [Z3Prover, repositorio oficial](https://github.com/Z3Prover/z3) | Verificación de restricciones en teorías soportadas; no verifica texto libre. |
| NEAT | [Stanley y Miikkulainen, 2002](https://pubmed.ncbi.nlm.nih.gov/12180173/) | Neuroevolución en tareas investigadas. |
| NSGA-II | [Deb et al., 2002](https://ieeexplore.ieee.org/document/996017) | Selección multiobjetivo; nuestra terna es una adaptación. |
| TMS | [Doyle, 1979](https://www.sciencedirect.com/science/article/abs/pii/0004370279900080) | Justificaciones y revisión de creencias. |
| MDL | [Rissanen, 1978](https://www.sciencedirect.com/science/article/pii/0005109878900055) | Selección por longitud descriptiva; no es política de borrado. |
| Soar | [Laird, 2022](https://arxiv.org/abs/2205.03854) | Arquitectura cognitiva de referencia. |
| NARS | [Wang, publicaciones](https://cis.temple.edu/~wangp/papers.html) | Razonamiento con conocimiento y recursos limitados. |
| DreamCoder | [Ellis et al.](https://arxiv.org/abs/2006.08381) | Abstracciones/procedimientos en dominios de investigación. |
| Validación adaptativa | [Dwork et al., 2015](https://arxiv.org/abs/1506.02629) | Riesgo de sobreajustar pruebas reutilizadas. |
| Grafo y procedencia | [RDF 1.1](https://www.w3.org/TR/rdf11-concepts/), [PROV-O](https://www.w3.org/TR/prov-o/) | Estándares de representación y trazabilidad. |
| PAES | [DEMRE: pruebas y temarios](https://portaldemre.demre.cl/paes/factores-seleccion/pruebas-acceso-paes) | Autoridad para materias y temario del proceso pertinente. |
| K3s/Kubernetes | [K3s: requisitos](https://docs.k3s.io/installation/requirements), [Kubernetes: instalación](https://kubernetes.io/docs/setup/) | Plano de control Linux; recursos y OS por verificar. |
| Docker/Helm | [Docker: imágenes multiplataforma](https://docs.docker.com/build/building/multi-platform/), [Helm: upgrades/rollback](https://docs.helm.sh/docs/intro/using_helm/) | Distribución y versiones, no backup de datos. |
| NetBird | [Registro con claves](https://docs.netbird.io/manage/peers/register-machines-using-setup-keys), [identidad de dispositivos](https://docs.netbird.io/manage/peers/bootstrap-via-config-file) | Claves de instalación para máquinas de servicio; dispositivos de usuario requieren autenticación apropiada. |
| Gemini / NVIDIA | [Precios Gemini API](https://ai.google.dev/gemini-api/docs/pricing), [NVIDIA NIM](https://developer.nvidia.com/nim) | Acceso, límites y costo dependen del plan, modelo y cuenta. |

Otras referencias y enlaces operativos del proyecto original se conservan en §22; son puntos de verificación, no promesas de disponibilidad. MDL se usa como principio de compresión, nunca como justificación automática de purga. Z3, Datalog, PyTorch, pgvector y librerías siguen como candidatos, no dependencias ya instaladas.

## 27. Registro de verificación

### 27.1. Contradicciones conciliadas

| Posible contradicción | Resolución vigente |
|---|---|
| Proyecto PAES frente a cerebro personal general | PAES es el primer módulo protegido y medible del cerebro, no se elimina ni se subsume de modo que pierda requisitos. |
| Mac como control plane K3s | Mac es administrador central; el plano de control K3s se ejecuta en Linux, posible VM del Mac. |
| Orquestación central frente a cantidad de clústeres | **Un solo clúster K3s** administra los cerebros incorporados; solo equipos Linux compatibles y de confianza son nodos, y cada cerebro del clúster queda fijado a su nodo y almacenamiento local. Otros equipos ejecutan únicamente su cerebro local por una vía validada. |
| Mac apagado frente a reinicio del equipo local | Continuidad y arranque local tras reinicio son requisitos de aceptación, incluso con Mac apagado; supervisor local o *static Pods* son candidatos, no soluciones validadas. Una sola instancia escritora por cerebro es obligatoria. |
| PostgreSQL central frente a SQLite personal | SQLite es autoridad por cerebro; PostgreSQL/Supabase solo para coordinación PAES compartida autorizada. |
| Instalación automática en cualquier OS | Experiencia Docker casi en un clic, con preflight, permisos, autenticación NetBird, enrolamiento, identidad, Gen V1, salud, rollback y revocación; su compatibilidad depende de la matriz comprobada y no promete portabilidad nativa universal. |
| Estado compartido frente a privacidad individual | Solo los agentes autorizados de un mismo cerebro comparten su estado; ni otros usuarios ni la administración del clúster reciben acceso al contenido por defecto. |
| Evolución autónoma frente a constitución | Solo evolucionan componentes autorizados; núcleo, límites, pruebas independientes y control del usuario permanecen protegidos. |
| Promoción automática frente a implementación no autorizada | Es comportamiento futuro dentro de límites explícitos, no permiso para ejecutarlo ahora. |
| Gemini/NVIDIA como pensamiento frente a autonomía | Son auxiliares; clasificar cada resolución como autónoma, mediada lingüísticamente, asistida o delegada, y medir autonomía estricta con todos los LLM desactivados. |
| Antigravity en ruta de recursos | Solo apoyo excepcional de desarrollo por decisión del usuario, no servicio del cerebro. |
| Gen con tres competidores frente a NSGA-II | Terna aprobada; Pareto/NSGA-II inspira comparación, sin atribuirle propiedades de implementación completa. |
| Bancos PAES y evolución del examinador | Examinador puede mejorar métodos, pero no acceder ni modificar su propia prueba reservada de aceptación. |
| Memoria inmutable frente a espacio finito | Registros originales se corrigen con trazas; retención/archivo/purga selectiva respetan dependencias y protección. |

### 27.2. Referencias comprobadas

Se contrastaron las afirmaciones científicas con publicaciones originales o páginas institucionales y los límites de K3s/Kubernetes, Docker, NetBird, Gemini y NVIDIA con documentación de sus responsables (§26) en la revisión documental de la versión 2.0. Las precisiones de la versión 2.1 son **requisitos de diseño y pruebas propuestas**, no una verificación nueva de soporte, disponibilidad o comportamiento. Las condiciones de costo, acceso, hardware y temario son variables y siguen marcadas como verificaciones previas a implementación. Los enlaces heredados no comprobados se retiraron de §22. Ninguna fuente se presenta como prueba de inteligencia general de esta arquitectura.

### 27.3. Preservación de requisitos

**Control de requisitos originales:** se preservan las tres pruebas y meta >800; DEMRE y temario completo; seis roles y seis memorias; clases, familias, genes y dos candidatos; bancos de entrenamiento, validación genética y examinación reservada; diagnóstico y ensayos completos cada 14 días por prueba; registro de horas, calendarios y métricas; investigación, inmunidad, recursos finitos, recuperación R1–R4, prompts maestros, hoja de ruta y checkpoints independientes de LLM. Los 27 rótulos del cierre original permanecen en §21; las doce subsecciones científicas y matemáticas, sus ecuaciones, condiciones y bibliografía permanecen en §§23 y 26, con precisión de la métrica de autonomía en §23.9.

**Control de las cinco precisiones 2.1:** (1) clúster K3s único, workers confiables, afinidad y volúmenes locales (§§10, 23.11, 25); (2) continuidad y arranque local tras reinicio con Mac apagado, sin dos ejecutores/escritores (§§10, 23.11, 24–25); (3) instalación Docker casi en un clic con preflight, permisos/autenticación NetBird, enrolamiento, identidad, Gen V1, salud, rollback y revocación (§§10, 23.11, 25); (4) cuatro clases excluyentes y prueba estructurada sin LLM (§§17, 23.9–10, 24–25); (5) prompt global y estado privado compartido solo entre agentes autorizados del mismo cerebro (§§3, 11.2, 19.1, 23.12). **Pendiente:** pruebas experimentales, diagnóstico real, mecanismos de arranque, umbrales, DDL, hardware, cuotas, licencias, compatibilidad, exclusión mutua y parámetros de recuperación. **No se ejecutó implementación.**

**Fin del Markdown maestro. Estado: diseño aprobado; validación e implementación pendientes.**
