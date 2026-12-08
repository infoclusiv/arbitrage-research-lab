# Fase 1 — registro de validación

- 2026-12-08: usuario verificó Python 3.11.9, clonó a60460e y conservó la captura inicial.
- Segunda captura anónima exitosa: 20261208T173312Z_515e2e1d, tres herramientas recibidas.
- Pruebas: JSON y SSE correctas; test_budget falló durante limpieza temporal con WinError 32. Causa: el context manager de sqlite3.Connection administra transacciones pero no cierra la conexión; la excepción del presupuesto puede mantener viva una referencia mediante el traceback.
- Corrección: contextlib.closing por fuera del context manager transaccional; prueba de eliminación explícita de archivo después de alcanzar el límite.
- Acceso gratuito: https://arb.sh/mcp documenta 500 llamadas de herramientas por día UTC, máximo 15 filas por listado, clave por Telegram @arbdotsh_bot y Authorization: Bearer. Sin clave 60 llamadas, 5 filas. El recolector cuenta los POST incluyendo protocolo, con límites locales conservadores 450/48 por 24h móvil.
- Añadido --key-prompt (clave en memoria) y --watch (20 min con clave, 180 min anónimo). Pendiente validar autenticación y pruebas en Windows. No hay reinicio automático, normalización ni simulación todavía. Los resultados son rankings parciales; no se presupone cobertura completa ni rentabilidad.

- 2026-12-08: modo autenticado validado por salida de usuario; 10 capturas completas y una parcial durante 3 h 20 min, 32 llamadas de mercado exitosas. HTTP 520 en best_price_gaps de la captura 20261208T210419Z_5e8d552d detuvo el proceso anterior. Se conserva la captura parcial y se implementa recuperación a nivel de captura, backoff, tratamiento de Retry-After, contadores y hora local. Las capturas posteriores no reconstruyen datos ausentes. Pruebas nuevas pendientes de ejecución en Windows.
