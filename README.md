# Polymarket Sports Smart Money Bot

Bot informativo de Telegram para analizar mercados deportivos de Polymarket, detectar Smart Money de traders top y construir un histórico propio de resultados por deporte, tipo de mercado y wallet.

No conecta wallets, no coloca apuestas, no hace trading real y no garantiza resultados.

## Menú Principal

Al usar `/start` el bot muestra:

```text
🔥 Top 3 del día
📊 Resultados
🚨 Alertas Smart Money

🏀 NBA
🏈 NFL
⚾ MLB
🇲🇽 LMB
⚽ Soccer
🌎 FIFA World Cup
🎾 Tennis
```

## Nuevas Categorías

- `🌎 FIFA World Cup`: busca mercados relacionados con Copa Mundial FIFA, World Cup y selecciones nacionales.
- `🇲🇽 LMB`: busca mercados relacionados con Liga Mexicana de Beisbol, LMB y equipos mexicanos.

Si no hay mercados activos, el bot responde con un mensaje amigable.

## MLB y LMB

Al seleccionar MLB o LMB aparece un submenú:

```text
🏆 Ganador del juego
📈 Over / Under carreras
🔥 Todo MLB/LMB
```

`📈 Over / Under carreras` solo intenta mostrar totales reales de carreras, por ejemplo:

```text
Yankees vs Red Sox: O/U 8.5
Over 8.5 runs
Under 7.5 runs
Más de 8.5 carreras
Menos de 7.5 carreras
```

Si no hay línea clara, el mercado se marca como `UNKNOWN` y no se muestra como Over/Under.

## Top 3 del Día

`🔥 Top 3 del día` analiza:

- NBA
- NFL
- MLB
- MLB Over/Under
- LMB
- LMB Over/Under
- Soccer
- FIFA World Cup
- Tennis

El ranking considera:

- Smart Money Score
- desempeño histórico de wallets por deporte
- tipo de mercado
- consenso
- volumen
- liquidez
- concentración de posiciones

## Ranking Interno de Wallets

El leaderboard global de Polymarket es global. Una wallet puede ser buena en política, pero mala en deportes, o buena en NBA y mala en MLB.

Por eso el bot ahora construye inteligencia histórica propia por:

- wallet
- deporte
- tipo de mercado

Modelo interno: `WalletSportStats`.

Campos principales:

- wallet
- username
- sport
- market_type
- total_picks
- wins
- losses
- voids
- win_rate
- roi_estimated
- avg_smart_money_score

## Comandos de Wallets

```text
/wallets_nba
/wallets_mlb
/wallets_lmb
/wallets_soccer
/wallets_fifa
/wallets_tennis
/wallets_nfl
```

Ejemplo:

```text
🔥 TOP MLB WALLETS

1. wallet_alpha
Win Rate: 74%
ROI: +18%
Picks: 32
```

Si no hay suficiente historial:

```text
Aún no tengo suficiente historial para generar ranking de wallets en este deporte.
```

## Resultados

Comandos:

```text
/resultados
/resultados mlb
/resultados lmb
/resultados fifa
/resultados soccer
/resultados_mlb_ou
/resultados_lmb_ou
/traders
```

El bot actualiza resultados:

- cada vez que consultas `📊 Resultados`
- automáticamente todos los días a las 12:00 AM hora de México

Status:

- `PENDING`: todavía no hay resultado final.
- `WIN`: el pick coincidió con el outcome ganador.
- `LOSS`: el pick falló.
- `VOID`: mercado cancelado o sin resultado claro.

## Over / Under Results

Ejemplo:

```text
📊 RESULTADOS MLB OVER / UNDER

✅ Over 8.5 Yankees vs Red Sox
❌ Under 7.5 Dodgers vs Padres

Resumen:
Aciertos: 1
Pérdidas: 1
Win Rate: 50.0%
ROI estimado: -8.4%
Pendientes: 1
```

## ROI Estimado

Si el pick gana:

```text
profit = (1 - avg_price) / avg_price
```

Si pierde:

```text
loss = -1
```

El ROI mostrado es el promedio de picks cerrados.

## Instalación Local

```bash
cd project
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Configura:

```env
TELEGRAM_BOT_TOKEN=tu_token
POLYMARKET_API_URL=https://gamma-api.polymarket.com
POLYMARKET_DATA_API_URL=https://data-api.polymarket.com
DATABASE_URL=
REDIS_URL=
```

Si `DATABASE_URL` queda vacío, usa SQLite local: `polymarket_bot.db`.

## Ejecutar

```bash
python -m bot.telegram_bot
```

## Archivos Principales

```text
bot/keyboards.py
bot/handlers.py
services/polymarket.py
services/smart_money.py
services/results_tracker.py
services/wallet_tracker.py
services/wallet_performance.py
services/alert_engine.py
services/market_interpreter.py
db/models.py
db/database.py
```

## Mi Leaderboard Smart Money

`Mi Leaderboard` es el ranking propio del bot. No depende solo del leaderboard global de Polymarket.

El bot guarda cada `TraderPick` cuando una wallet aparece en:

- un Smart Money Report
- el Top 3 del dia
- un reporte Over/Under
- una alerta de trader ganador

Cada `TraderPick` guarda wallet, username, deporte, tipo de mercado, juego, market_id, event_id, condition_id, pregunta exacta, pick del trader, precio de entrada, monto estimado, score, consenso y status.

Status posibles:

- `PENDING`: el mercado aun no esta resuelto.
- `WIN`: el pick del trader acerto.
- `LOSS`: el pick del trader fallo.
- `VOID`: mercado cancelado o sin resultado claro.

Cuando Polymarket resuelve un mercado, el bot compara el resultado oficial contra el pick guardado de cada trader y recalcula `InternalTraderLeaderboard`.

El leaderboard se puede consultar general, por deporte, por tipo de mercado y por deporte + tipo de mercado.

Comandos:

```text
/leaderboard
/traders
/traders_mlb
/traders_lmb
/traders_mlb_ou
/traders_lmb_ou
/traders_nba
/traders_nfl
/traders_soccer
/traders_fifa
/trader wallet_address
```

Si no hay historial suficiente, responde:

```text
Aun no tengo suficiente historial interno para generar este ranking.
```

Los traders con solo 1 pick cerrado aparecen como `Traders prometedores`, no como top principal.

## Calculos Internos

Win Rate:

```text
wins / (wins + losses) * 100
```

ROI estimado:

```text
WIN:  (1 - entry_price) / entry_price
LOSS: -1
VOID: 0
```

El ROI mostrado es el promedio de picks cerrados con precio disponible.

Rachas:

- `W4`: cuatro aciertos seguidos.
- `L2`: dos perdidas seguidas.

Sample size confidence:

- 1 pick cerrado: confianza baja
- 2 a 5 picks: confianza media
- 6 a 20 picks: confianza alta
- 20+ picks: confianza muy alta

Esto evita que una wallet 2-0 pese automaticamente mas que una 20-7.

## Winning Traders Watchlist

El bot crea una watchlist automatica de traders ganadores internos.

Una wallet entra si cumple:

- minimo de picks cerrados
- win rate minimo
- ROI positivo si esta configurado
- no mas de 2 perdidas seguidas

Variables:

```env
WINNING_TRADER_MIN_PICKS=2
WINNING_TRADER_MIN_WIN_RATE=65
WINNING_TRADER_REQUIRE_POSITIVE_ROI=true
```

## Alertas de Traders Ganadores

El MVP usa polling cada 60 segundos. No usa WebSocket todavia.

Cuando una wallet de la watchlist muestra nueva actividad deportiva publica en Polymarket, el bot manda una alerta a Telegram con trader, record interno, deporte, juego, mercado, pick detectado, precio, monto estimado y score.

Para evitar duplicados, el bot guarda cada `TraderAlert` y revisa:

- activity_id
- transaction_hash
- wallet + market_id + pick_side + timestamp

Variables:

```env
TRADER_ALERTS_ENABLED=true
TRADER_ALERT_POLL_INTERVAL_SECONDS=60
TRADER_ALERT_MIN_AMOUNT=0
TRADER_ALERT_ONLY_SPORTS=true
```

## Filtro Premium de Alertas y Top 3

El bot no muestra ni promete una probabilidad real de ganar de 90%.

`Smart Money Confidence >= 90/100` es un score interno de calidad de señal. Combina fuerza de smart money, consenso, historial interno y datos disponibles del mercado.

Para reducir ruido:

- las alertas solo se envian si `Smart Money Confidence >= 90/100`
- si una señal no llega a 90/100, se guarda en base de datos pero no se manda por Telegram
- hay limite diario de alertas
- hay cooldown entre alertas
- se evita duplicar alertas por activity_id, transaction_hash o combinacion wallet/mercado/pick

Variables:

```env
MIN_ALERT_CONFIDENCE_SCORE=90
MAX_ALERTS_PER_DAY=5
ALERT_COOLDOWN_MINUTES=30
```

El `Top 3 del dia` ahora solo muestra picks con momio americano entre `-220` y `-180`.

Este rango equivale aproximadamente a probabilidad implicita entre 64.7% y 68.8%.

Variables:

```env
MIN_AMERICAN_ODDS=-220
MAX_AMERICAN_ODDS=-180
```

Si Polymarket entrega precio decimal/probabilidad entre 0 y 1, el bot lo convierte a momio americano:

```text
american_odds = -100 * probability / (1 - probability)
```

Ejemplo:

```text
0.65 -> -186
```

## Bankroll

El bot puede mostrar un monto sugerido conservador basado en bankroll.

Variable:

```env
USER_BANKROLL_MXN=2000
```

Reglas:

- score 90 a 94: 2% del bankroll
- score 95 o mas: 3% del bankroll
- nunca mas de 3%

Con bankroll de `$2,000 MXN`:

- 2% = `$40 MXN`
- 3% = `$60 MXN`

## Aviso

Este bot es solo informativo. No garantiza resultados. Apuesta con responsabilidad.
