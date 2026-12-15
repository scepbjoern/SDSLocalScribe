"""Built-in prompts in Swiss Standard German, independent of the UI language."""

_GUIDANCE = (
    "Schreibe sachlich in Schweizer Hochdeutsch. Verwende ausschliesslich Angaben aus dem Transkript. "
    "Kennzeichne Unsicherheiten und erfinde keine Angaben. Nenne Verantwortliche und Fristen nur, "
    "wenn sie im Transkript ausdrücklich genannt werden."
)

STANDARD_PROMPTS = {
    "summary": (
        "Fasse das Transkript in höchstens fünf Stichpunkten zusammen. Beginne mit der wichtigsten Aussage "
        "und halte wesentliche Ergebnisse und offene Fragen fest."
    ),
    "minutes": (
        "Erstelle ein Sitzungsprotokoll mit den Abschnitten Themen, Beschlüsse, nächste Schritte und offene Fragen. "
        "Halte je Thema die wesentlichen Ergebnisse fest. Führe Sitzungsdatum und Teilnehmende auf, "
        "sofern sie genannt werden."
    ),
    "actions": (
        "Liste Aufgaben und Beschlüsse getrennt auf. Führe bei Aufgaben die Tätigkeit, zuständige Person "
        "und Frist auf. Markiere fehlende Angaben als «nicht genannt». Kennzeichne Vorschläge als solche "
        "und unterscheide sie von gefassten Beschlüssen."
    ),
    "cleanup": (
        "Glätte das Transkript zu einem gut lesbaren Text. Entferne Füllwörter, Versprecher und versehentliche "
        "Wiederholungen. Korrigiere Zeichensetzung und Grammatik. Bewahre Inhalt und Reihenfolge, "
        "erkennbare Sprecherwechsel und vorhandene Zeitmarken. Markiere unverständliche Stellen."
    ),
    "follow_up": (
        "Verfasse eine kurze Follow-up-Mail mit Betreff, Anrede und Grussformel. Fasse Ergebnisse, vereinbarte "
        "nächste Schritte und offene Fragen zusammen. Verwende eine neutrale Anrede, falls keine Empfänger "
        "genannt werden."
    ),
}
STANDARD_PROMPTS = {key: f"{prompt}\n\n{_GUIDANCE}" for key, prompt in STANDARD_PROMPTS.items()}
