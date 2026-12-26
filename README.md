# ⚓ Navy — Bot Discord

Bot in **Python** (`discord.py`) per la community Navy. Tutto in italiano, tema navy `#172C53`.

## Funzioni

- **Benvenuto automatico** con immagine navy e reazione ⚓.
- **Verifica** con reaction role: ⚓ assegna `Verificato`, togliendo la reazione il ruolo viene rimosso.
- **Boost**: ringraziamento automatico e reazione ❤️ al messaggio di boost.
- **XP e livelli**: curva esponenziale fino a 100.000 XP (Livello 100), bonus a ogni livello, barra XP, classifica e gara al livello massimo.
- **Ticket**: pannello con pulsante, canale privato, presa in carico, chiusura e trascrizione su `ticket-logs`.
- **Sondaggi**, **giveaway**, **candidature staff** e **pulizia messaggi**.

## Comandi slash

| Comando | Permessi |
|---|---|
| `/sondaggio` | Ruoli staff configurati |
| `/giveaway` | Ruoli staff configurati |
| `/gara-livelli` | Ruoli staff configurati |
| `/ticket` | Tutti (apre un ticket) |
| `/pulisci [quantita]` | Solo amministratori |
| `/classifica` | Tutti |
| `/livello [membro]` | Tutti |

I permessi e l'attivazione di ogni comando si gestiscono dalla dashboard.

## Dashboard locale

```powershell
python dashboard.py
```

Apre `http://127.0.0.1:8765` nel browser. Da qui puoi:
- attivare/disattivare ogni comando e scegliere i ruoli autorizzati;
- modificare testi di benvenuto, verifica e boost, emoji e immagine;
- regolare XP, cooldown, bonus e ID di canali/ruoli;
- modificare le domande delle candidature e configurare i ticket (canali, ruoli di supporto, testi);
- vedere lo stato del bot e i dati salvati.

Le modifiche vengono salvate in `settings.json` e applicate dal bot in esecuzione entro 3 secondi, senza riavvio.

## Avvio del bot

```powershell
python -m pip install -r requirements.txt
python main.py
```

Sull'host imposta `DISCORD_TOKEN` (e `GUILD_ID` se il bot è in più server). Abilita **Server Members Intent** nel Developer Portal. Il token non va mai committato: `config.json` è nel `.gitignore`.

## Dati salvati

`data/levels.json`, `data/polls.json`, `data/giveaways.json`, `data/applications.json`, `data/verify.json` e `data/roles.json` sono file locali: se cambi host, copia la cartella `data/` per non perdere XP e storico.
