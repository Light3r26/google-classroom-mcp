# Classroom Privacy MCP

Server MCP locale, in sola lettura, per consultare metadati strutturati di corsi e materiali Google Classroom. È ispirato alla struttura e al trasporto stdio di [teams-mcp](https://github.com/Maro314o/teams-mcp), ma usa le API ufficiali Google e OAuth. Funziona con client agentici che supportano server MCP locali via **stdio**; non è possibile garantire la compatibilità con ogni prodotto o con client esclusivamente HTTP.

## Funzioni e confini di privacy

- `get_setup_status()`: verifica solo in locale se esiste un token utilizzabile con esattamente gli scope richiesti. Restituisce solo `{"configured": true/false}`: mai percorso del token, account, scope o valori delle credenziali, e non contatta Google.
- `list_courses(page_size=50, page_token=null)`: una pagina di corsi accessibili, ciascuno con un `course_id` opaco (handle valido solo nel processo corrente) e il suo stato.
- `list_materials(course_id, page_size=50, page_token=null)`: una pagina dei materiali pubblicati di un corso, ciascuno con `material_id` e `topic_id` opachi, stato e data di aggiornamento. `course_id` è l'handle restituito da `list_courses`; in compatibilità è accettato anche un ID grezzo fornito esplicitamente dall'utente, dopo validazione del formato.

Ogni pagina restituisce `next_page_token` come handle opaco: se non è `null`, passalo alla chiamata successiva. Gli handle (corsi, materiali, argomenti, pagine) scadono al riavvio del server: in tal caso ripeti la chiamata di elenco invece di riusare valori precedenti. `page_size` è compreso tra 1 e 100; Google può restituire meno elementi. La visibilità dipende dall'account, e l'assenza di risultati non dimostra l'assenza di altri contenuti in Classroom.

Il server non implementa API per profili, docenti, studenti, elenchi, consegne o voti. Non richiede gli scope dei compiti, che possono includere accesso a consegne e voti, né alcuno scope di profilo: nome ed e-mail dell'account non vengono mai richiesti e quindi non possono raggiungere l'agente. Richiede solo `classroom.courses.readonly` e `classroom.courseworkmaterials.readonly`, verificati in modo esatto sia al login sia sul file token locale; la chiamata limita anche i campi richiesti a Google tramite `fields` e il server applica ulteriori allowlist con validazione di tipi e formati. Gli ID grezzi di Google, i `nextPageToken` grezzi e gli ID degli argomenti non raggiungono mai l'agente: sono sostituiti dagli handle sopra descritti. Esclude titoli, descrizioni, nomi, allegati e link perché il testo libero può contenere dati personali: pertanto **non consente di leggere o scaricare il contenuto didattico**. Gli errori restituiti sono generici: non includono corpo delle risposte, URL, percorsi locali, token né dettagli OAuth.

Questo riduce l'esposizione, ma non garantisce anonimato: stati, orari di aggiornamento e associazione di un account a un corso (tramite gli handle) possono essere dati personali o permettere correlazioni. Google riceve le richieste autenticate; l'agente e il suo provider ricevono i metadati restituiti. Gli scope OAuth sono permessi concessi all'app, più ampi delle singole chiamate effettivamente implementate. Proteggi credenziali e token e usa il server solo se questo livello di trattamento è accettabile.

## Configurazione

Occorrono Python 3.11+, `uv` (oppure pip), un browser sullo stesso computer e un progetto Google Cloud. Un amministratore Workspace può dover abilitare o approvare l'app. Non incollare token, password o file OAuth nelle chat.

1. Nel [Google Cloud Console](https://console.cloud.google.com/) crea o seleziona un progetto, abilita Google Classroom API, configura la schermata consenso OAuth e, se l'app è in modalità test, aggiungi il tuo account come utente di prova. Crea un client OAuth di tipo **applicazione desktop** e scarica il JSON in una posizione privata. Segui la [guida OAuth per app desktop](https://developers.google.com/identity/protocols/oauth2/native-app).
2. Dalla cartella del progetto esegui `uv sync` e poi `uv run classroom-mcp-login /percorso/privato/client_oauth.json`. Accedi e autorizza nel browser. Il token viene salvato in `~/.config/classroom-mcp/token.json` con permessi 0600 su sistemi Unix. Per scegliere un'altra posizione, imposta `CLASSROOM_MCP_TOKEN` sia per il login sia per il server. Il file OAuth del client e il token devono rimanere privati e fuori dal repository.
3. Configura il client MCP con il percorso assoluto al comando del progetto. Per client che accettano il formato JSON comune:

```json
{
  "mcpServers": {
    "classroom": {
      "command": "/percorso/assoluto/classroom-privacy-mcp/.venv/bin/classroom-mcp",
      "args": []
    }
  }
}
```

Sostituisci il percorso con quello effettivo; su Windows usa l'eseguibile in `.venv\\Scripts`. La procedura per registrare il server e ricaricarlo varia secondo l'app. Dopo la registrazione apri una nuova conversazione locale (una già aperta non ricarica l'elenco dei tool) e verifica `get_setup_status`, quindi `list_courses` con una pagina piccola. Il processo usa stdout esclusivamente per MCP; il login è separato e va lanciato da terminale, non come tool dell'agente. Per revocare l'accesso usa la [pagina dei collegamenti dell'account Google](https://myaccount.google.com/connections), poi elimina il token locale. Se cambi account o scope, ripeti il login.

## Sviluppo e verifica

Esegui `uv run --locked python -m unittest discover -s tests -v`. I test usano risposte simulate e non contattano Google; includono verifiche di non-fuga per il confine privacy (`tests/test_privacy.py`): payload fittizi misti con nomi, e-mail, ID grezzi, token di paginazione e campi futuri non devono mai comparire nei risultati dei tool. L'integrazione reale richiede un account e un progetto OAuth autorizzati: senza di essi non può essere verificata end-to-end.

Documentazione: [API corsi](https://developers.google.com/workspace/classroom/reference/rest/v1/courses/list), [API materiali](https://developers.google.com/workspace/classroom/reference/rest/v1/courses.courseWorkMaterials/list), [trasporti MCP](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports).
