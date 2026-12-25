# Ressources d'interface locales

Les fichiers de distribution sont conservés sans modification. L'application charge ces copies locales ; aucune installation npm/pip n'est nécessaire.

| Distribution | Version conservée | Licence et origine |
| --- | --- | --- |
| Bootstrap CSS et bundle JavaScript | 5.3.2 | [Licence locale](bootstrap/5.3.2/LICENSE), [tag officiel](https://github.com/twbs/bootstrap/tree/v5.3.2) ; distributions identiques aux anciennes URL jsDelivr épinglées. |
| Bootstrap Icons CSS et polices WOFF/WOFF2 | 1.11.3 | [Licence locale](bootstrap-icons/1.11.3/LICENSE), [tag officiel](https://github.com/twbs/icons/tree/v1.11.3). Les deux variantes CSS déjà utilisées sont conservées. |
| Chart.js UMD déjà présent | 4.4.2 | [Licence locale](chartjs/LICENSE.md), [tag officiel](https://github.com/chartjs/Chart.js/tree/v4.4.2). Le fichier préexistant n'a pas été réécrit. |
| Police Inter (variable, WOFF2) | 4.1 | [Licence locale](inter/4.1/LICENSE.txt) (SIL Open Font License 1.1, pas MIT), [tag officiel](https://github.com/rsms/inter/tree/v4.1). Direction de design D : seule police du logiciel, déclarée par `@font-face` dans `static/css/theme_d.css`. |

Composants déjà inclus dans les bundles, sans nouveau chargement séparé :

- Popper Core **2.11.8**, inclus dans Bootstrap : [licence](bootstrap/5.3.2/LICENSE.popperjs.md). Version recoupée avec le [lock du tag Bootstrap 5.3.2](https://github.com/twbs/bootstrap/blob/v5.3.2/package-lock.json).
- `@kurkle/color` **0.3.2**, inclus dans Chart.js : [licence](chartjs/LICENSE.kurkle-color.md), [source officielle](https://github.com/kurkle/color/tree/v0.3.2). Version déjà inscrite dans le bandeau du bundle Chart.js.

Toutes ces licences sont MIT, sauf celle de la police Inter (OFL 1.1, libre de diffusion avec le logiciel) ; les notices originales et les en-têtes des bibliothèques sont conservés. Les source maps référencées sont également locales et contiennent leurs sources de débogage.

Le fichier [vendor-manifest.json](vendor-manifest.json) consigne les 17 fichiers de distribution/licence, versions, URL publiques de provenance, dates de récupération ou de vérification, taille et SHA-256. Il contient aussi les comparaisons d'octets aux tags officiels pour Bootstrap CSS/JS et Icons CSS, ainsi qu'à la distribution jsDelivr 4.4.2 pour le Chart.js préexistant. Toutes ces comparaisons sont identiques.

L'inventaire a trouvé sept chargements CDN, correspondant à quatre URL distinctes dans `base.html`, `404.html` et `500.html`. Ils étaient tous versionnés ; aucune version d'une ancienne ressource non épinglée ou mise en cache n'est supposée. Chart.js était déjà local et versionné dans son bandeau.

Les liens INSEE, Légifrance, Tesseract et Google Maps ouverts volontairement restent disponibles : ce sont des destinations facultatives, pas des ressources nécessaires au rendu. Les URL documentaires dans les licences, les commentaires et les espaces de noms SVG ne constituent pas des chargements réseau.
