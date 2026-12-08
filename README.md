# Arbitrage Research Lab

Laboratorio cuantitativo de investigación de arbitraje entre exchanges de derivados. El objetivo es determinar si el funding, la convergencia de precios o su combinación generan beneficios netos sostenibles frente a costos, restricciones de capital y eventos extremos.

**Estado:** fase 1, validación de fuentes y recolección inicial. No ejecuta órdenes ni utiliza fondos reales.

## Preguntas de investigación

- ¿Qué proporción de candidatos conserva una expectativa positiva después de comisiones, deslizamiento y divergencia de precios?
- ¿Cuánto capital total, incluidas las reservas de margen de ambas piernas, se necesita?
- ¿Cuántas ganancias pequeñas puede borrar una pérdida extrema?
- ¿Cuánto persisten el funding y el spread? ¿Qué sucede si no convergen o si una pierna no puede cerrarse?
- ¿Es mejor el enfoque híbrido que funding puro, spread puro o no operar?

## Arquitectura prevista

Agregadores (arb.sh, fundingarb.tech, arbxyz.com) → descubrimiento de candidatos → APIs públicas de exchanges → cotizaciones y profundidad sincronizadas → datos históricos → paper trading → evaluación fuera de muestra → dashboard.

El MVP utiliza solo arb.sh por su acceso MCP documentado. Las demás integraciones dependen de verificar acceso autorizado, condiciones y límites. Los resultados de agregadores son señales, no ejecuciones.

## Inicio en Windows

Requisitos: Python 3.11+ y Git. No se necesitan dependencias externas para el recolector inicial.

```powershell
git clone https://github.com/infoclusiv/arbitrage-research-lab.git
cd arbitrage-research-lab
python src/collect_arb.py
python -m unittest discover -s tests
```

La clave opcional de arb.sh se puede ingresar de forma oculta con `python src/collect_arb.py --key-prompt` o mediante la variable de entorno `ARB_API_KEY`. Nunca colocarla en el código ni en Git. El acceso anónimo funciona sin clave. Véase [documentación oficial](https://arb.sh/mcp).

Los datos quedan locales bajo `data/`, excluidos de Git. El modo `--watch` repite cada 20 minutos con clave (432 POST como máximo estimado por 24 horas de operación normal) o cada 180 minutos sin clave (48 POST). Se contabilizan conservadoramente todos los POST en una ventana móvil local de 24 horas, incluso fallos; límites 450 y 48 respectivamente. El presupuesto es compartido entre modos. No incluye consultas externas al recolector. El modo continuo conserva capturas parciales y reintenta con una nueva captura ante fallos HTTP 408/429/5xx, errores de red o presupuesto local agotado. Usa espera progresiva desde 60 segundos, respeta Retry-After y conserva la cuota SQLite. Ante 401/403 u otros fallos no clasificados como transitorios se detiene. Imprime contadores de sesión y la próxima captura en hora local. Ctrl+C lo detiene; todavía no es un servicio de Windows ni arranca automáticamente tras reiniciar. Validar primero una captura autenticada. Conservar el respaldo local de la primera captura.

## Documentación

- [Plan de investigación](docs/RESEARCH_PLAN.md)
- [Registro de datos](docs/DATA_CONTRACT.md)

## Seguridad y limitaciones

Solo lectura y simulación. Sin credenciales de exchanges ni automatización de órdenes. Los costos desconocidos no son cero. No se asume convergencia ni funding constante. Las estimaciones del proveedor no constituyen beneficios ejecutados. La cobertura gratuita es parcial; no se debe confundir el número de pares identificado con el número de filas realmente recibido.
