# Istruzioni per agenti: Google Classroom MCP

Questo file raccoglie le decisioni operative per chi **sviluppa il repository**. Il `README.md` è invece la guida per chi usa il server.

## Architettura

- `src/classroom_mcp/server.py` espone i tool MCP su stdio, in modo agnostico rispetto all'agente (comando generico: percorso di `.venv/bin/classroom-mcp` del checkout, nessun argomento). stdout è riservato al protocollo.
- `classroom.py` è il client interno: interroga solo gli endpoint fissi `/courses` e `/courses/{id}/courseWorkMaterials`, chiede a Google solo i campi in `COURSE_FIELDS`/`MATERIAL_FIELDS` tramite `fields` e conserva solo valori scalari delle chiavi consentite.
- `privacy.py` è il confine tra payload interni e agente (vedi sotto): ogni risultato dei tool passa per le proiezioni `project_*` in `server.py`.
- `auth.py` gestisce il login OAuth (CLI separata `classroom-mcp-login`, mai un tool MCP), il caricamento del token e `is_configured()`.
- Il progetto usa `uv`: dipendenze con `uv add`/`uv remove` includendo `pyproject.toml` e `uv.lock`; verifica con `uv run --locked ...`. Non creare un secondo ambiente o un file requirements parallelo senza una ragione specifica.
- Una conversazione già aperta non ricarica l'elenco dei tool dopo la registrazione o un aggiornamento del server: verificare da una nuova conversazione locale. Un server stdio locale non è disponibile nelle conversazioni remote/cloud.

## Privacy verso l'agente (decisione 0.2.0)

- Il confine è `src/classroom_mcp/privacy.py`: ogni risultato dei tool passa per le proiezioni `project_*` in `server.py` prima di raggiungere l'agente (e quindi il provider del modello). Non restituire mai payload interni grezzi da un tool e non aggiungere campi alle allowlist senza averne verificato la natura: nomi, e-mail, titoli, descrizioni, allegati, link, codici di iscrizione e campi futuri sconosciuti restano fuori per impostazione predefinita. Il client non richiede testi liberi a Google: non richiederli e non filtrarli a posteriori.
- Gli ID grezzi assegnati da Google (`id` di corso e materiale, `topicId`) e il `nextPageToken` grezzo non raggiungono mai l'agente: sono sostituiti da handle opachi in-process (`course-`/`material-`/`topic-`/`page-`), casuali, non reversibili e validi solo nel processo. Un `course_id` grezzo è accettato solo se fornito esplicitamente dall'utente e dopo validazione del formato; per i cursori di paginazione non esiste passthrough grezzo. Dopo un riavvio del server gli handle scadono: va ripetuta la chiamata di elenco.
- `get_setup_status` restituisce solo il booleano `configured` (token locale presente, leggibile, con esattamente gli scope richiesti e valido o rinnovabile, senza contattare Google). Il percorso del file token, l'account e gli scope non sono esposti via MCP; la posizione del token si gestisce fuori dal protocollo con `CLASSROOM_MCP_TOKEN`.
- Scope: solo `classroom.courses.readonly` e `classroom.courseworkmaterials.readonly`, verificati in modo esatto al login e sul file token locale (gli scope salvati nel file sono la fonte per i token caricati: `granted_scopes` non è popolato in quel caso). Non aggiungere scope per profili, studenti, docenti, compiti, consegne o voti, né endpoint equivalenti, senza una decisione privacy esplicita: non è richiesta alcuna funzionalità che li giustifichi.
- Le proiezioni validano tipi e formati: solo scalari dal client interno, solo stati enum-like e timestamp RFC 3339 verso l'agente, stringhe ripulite da e-mail, codici fiscali, URL e percorsi home. Un valore annidato sotto una chiave consentita viene scartato, mai inoltrato; una collezione non-lista è un errore, non un elenco vuoto.
- Gli errori verso l'agente sono generici e senza concatenazione (`from None`): corpo delle risposte HTTP, URL delle richieste (contengono ID grezzi e token di paginazione), percorsi del token e dettagli OAuth non devono comparire in messaggi, traceback mostrati o log condivisi. Il server rilancia solo `ValueError`/`RuntimeError` con messaggi già generici e statici dei layer interni e sostituisce qualunque altra eccezione con un messaggio generico.
- Credenziali e token: non richiederli, stamparli, registrarli o trasferirli in chat; il login avviene nel browser locale avviato dalla CLI dal terminale dell'utente. Il file token resta 0600 con sostituzione atomica, fuori dal repository (`.gitignore` copre anche nomi `*token*.json`/`*credentials*.json`/`client_secret*.json`).
- Ogni nuovo campo o endpoint richiede un test di non-fuga in `tests/test_privacy.py` con payload fittizio misto (identificativi grezzi, e-mail, nomi, campi futuri, valori annidati) che dimostri che quei valori non compaiono nel risultato del tool.
- Rischio residuo dichiarato: handle, stati e orari di aggiornamento sono metadati associabili all'account e possono permettere correlazioni; gli scope OAuth concessi a Google sono più ampi delle singole chiamate implementate. Documentarlo, non dichiarare l'anonimato assoluto.

## Verifica

- Esegui `uv lock --check` e `uv run --locked python -m unittest discover -s tests`. I test usano risposte simulate e non contattano Google.
- Per modifiche al trasporto, ai tool o alle proiezioni verifica anche una vera inizializzazione MCP e una chiamata tool (anche con script JSON-RPC neutro o un client diverso da quello in uso); non affermare compatibilità o comportamento end-to-end non verificati. Senza un account e un progetto OAuth autorizzati, l'integrazione reale con Google non è verificabile: dichiararlo.
- Se modifichi un tool o il suo comportamento, aggiorna README e docstring dei tool mantenendo coerenti nomi, parametri, handle ed effetti collaterali. Mantieni allineata la versione tra `pyproject.toml` e `uv.lock`.
- Non leggere o stampare il token locale durante le verifiche; riportare solo esiti e conteggi.
- Dopo commit delle modifiche, eseguire anche il push del branch su `origin`, salvo diversa indicazione esplicita dell'utente; se il push fallisce, comunicarlo con il motivo senza dichiarare pubblicate le modifiche.
