# Plan de investigación

## Objetivo
Estimar la distribución de resultados netos, no maximizar APR anunciado. Hipótesis nula: el rendimiento neto fuera de muestra no supera el de no operar, considerando capital ocioso y riesgo de cola.

## Experimentos
Comparar funding puro, spread puro, híbrido con ambos favorables, convergencia con funding adverso, funding de corta duración, reversión estadística y spot/perpetuo. Predefinir entradas, salidas, límites de tiempo y criterios de selección. Evaluar tamaños de 100, 250, 500, 1000, 5000 y 10000 USD por pierna, sujetos a disponibilidad de datos. Horizontes de 15 minutos a 7 días. No tratar cada snapshot repetido como oportunidad independiente.

## Fases y criterios de aceptación
1. Descubrimiento: guardar respuestas y esquemas originales, validar errores, límites y cobertura. Prueba manual del 2026-12-08 exitosa para tres herramientas. 
2. Recolección: capturas repetibles, timestamps UTC, presupuesto de consultas persistente, detección de duplicados y huecos. Validar condiciones de almacenamiento y uso.
3. Validación directa: normalizar contratos (multiplicador, moneda, activo subyacente, vencimiento, tipo de margen), comprobar equivalencia; obtener libros BID/ASK, profundidad, marcas, índices, funding liquidado y horarios; registrar antigüedad, latencia y desconexiones. Descartar instrumentos incompatibles.
4. Simulación: entrada long al ask y short al bid; cierre long al bid y short al ask; consumir profundidad para tamaño objetivo, sin duplicar costos de spread o deslizamiento. Usar cantidades equivalentes del subyacente, comisiones por ejecución y funding real por instante de liquidación. Simular ejecuciones parciales, latencia, riesgo de pierna, margen independiente, liquidaciones, colateral, transferencias y capital reservado. No imputar cero a datos desconocidos.
5. Validación: separar temporalmente entrenamiento y prueba; evitar lookahead y sesgo de supervivencia, registrar rechazos y oportunidades desaparecidas. Comparar contra no operar. Estimar incertidumbre con bloques temporales que preserven dependencia.
6. Dashboard: rendimiento por capital total, beneficio por hora de capital comprometido, expectativa, profit factor, drawdown, CVaR, peor excursión adversa, recuperación, tasa de ejecución y ganancias promedio borradas por pérdidas extremas.
7. Estrés: cambios bruscos de funding, spread, liquidez, caída de exchange, depeg de colateral y costos mayores. No inferir seguridad de ausencia de eventos raros.

## Estado y decisiones
MVP local Windows/Python 3.11, datos privados fuera de Git, solo lectura. SQLite para control de captura y posteriormente Parquet/DuckDB para análisis. Empezar con arb.sh, evaluar acceso permitido a las otras fuentes. 30 días exploratorios y al menos 90 días como objetivo inicial, no garantía de validez. No hay estrategia rentable validada ni autorización para órdenes reales.

## Captura inicial
2026-12-08T17:29:45Z: 3511 pares funding identificados, 3258 con estimación neta histórica, 584 positivos y 2674 negativos; 253 sin cifra. 4902 pares de precios identificados, 33 en el escenario favorable de convergencia reportado. Tamaño predeterminado 10000 USD por pierna, al menos una pierna DEX por defecto. Estas cifras son agregadas del proveedor, no filas individuales ni resultados de paper trading. La salida local de consola está truncada; conservar JSON completos localmente.
