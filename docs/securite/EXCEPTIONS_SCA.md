# Exceptions de l'analyse de composants (SCA)

`make api-audit` (pip-audit) échoue sur toute vulnérabilité connue d'une dépendance
installée. Une exception n'est admise que si **aucune version corrigée n'existe**, si
Kora **n'atteint pas** le code vulnérable, et avec une date de réexamen. Chaque exception
figure dans `SCA_EXCEPTIONS` (Makefile) et dans ce tableau ; `tests/test_exceptions_sca.py`
échoue dès que la version vulnérable n'est plus celle installée, pour que l'exception soit
retirée au lieu de rester.

| Identifiant | Paquet (version) | Constat | Pourquoi Kora n'est pas exposé | Ouverte le | Réexamen |
|---|---|---|---|---|---|
| GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940) | pillow 13.0.0 (dépendance de reportlab) | Division entière `INT32_MIN / -1` dans `ImageMath` (image mode `I` issue d'un TIFF forgé) : arrêt du processus. Aucune version corrigée publiée au 2026-12-22. | Le code de Kora n'importe jamais Pillow ; aucune dépendance installée n'appelle `ImageMath` (recherche dans `site-packages` hors `PIL/`) ; les pièces acceptées sont PDF, JPEG, PNG et WebP, jamais TIFF (type lu dans le contenu). | 2026-12-22 | à la publication de pillow 13.0.1+ (Dependabot), au plus tard 2027-01-22 |
