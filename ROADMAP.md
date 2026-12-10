# Roadmap

## Programmazione settimanale

Un programma del termostato che, giorno per giorno, accende il condizionatore in caldo o in freddo nelle fasce orarie scelte, con una temperatura per ogni fascia.

- **Card di programmazione**: una riga per giorno della settimana con le fasce disegnate su una barra di 24 ore. Le fasce si aggiungono, si spostano e si allungano a tocco. Si può copiare un giorno sugli altri, per esempio "lunedì → tutti i feriali".
- **Ogni fascia ha** ora di inizio e di fine, modalità (caldo, freddo o auto) e temperatura desiderata o intervallo. Si può anche usare un profilo, per esempio Notte.
- **Fuori dalle fasce** il termostato si spegne, oppure passa a un profilo scelto (per esempio Fuori).
- **Interruttore "Programma attivo"** per entità, così il programma si sospende senza perderlo. Una modifica manuale (dalla card, dal telecomando, da un'automazione) vale fino all'inizio della fascia successiva.
- **Programmi stagionali** (estate in freddo, inverno in caldo), scelti a mano o in base alla data.
- **Dove salvarlo**: nell'integrazione, con lo storage di Home Assistant, così sopravvive ai riavvii e non servono helper o automazioni. Si gestisce anche con dei servizi (per esempio `virtual_conditioner.set_schedule`), così si può comandare da automazioni o script.
- **Da valutare**: riusare l'entità `schedule` di Home Assistant per le fasce, oppure un formato proprio che contenga anche modalità e temperatura.

## Pubblicazione

- Prova a casa con Broadlink, aletta e condizionatore veri.
- Screenshot nel README.
- Inserimento nell'elenco predefinito di HACS (oggi si aggiunge come repository personalizzato).
