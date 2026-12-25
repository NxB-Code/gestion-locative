"""Documentation retirée de la version publique."""
from html.parser import HTMLParser

class _Formulaire(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self, cible):
        super().__init__(convert_charrefs=True)
        self.cible, self.dans, self.champs = cible, False, {}
        self._select, self._options, self._textarea = None, [], None
        self._option_valeur = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'form':
            self.dans = (a.get('action') or '').split('?')[0].endswith(self.cible)
            return
        if not self.dans:
            return
        if tag == 'input' and a.get('name') and 'disabled' not in a:
            genre = (a.get('type') or 'text').lower()
            if genre in ('submit', 'button', 'image', 'file'):
                return
            if genre in ('checkbox', 'radio'):
                if 'checked' in a:
                    self.champs[a['name']] = a.get('value', 'on')
                return
            self.champs[a['name']] = a.get('value', '')
        elif tag == 'select' and a.get('name'):
            self._select, self._options = a['name'], []
        elif tag == 'option' and self._select:
            self._option_valeur = [a.get('value'), 'selected' in a, '']
            self._options.append(self._option_valeur)
        elif tag == 'textarea' and a.get('name'):
            self._textarea = a['name']
            self.champs[self._textarea] = ''

    def handle_data(self, data):
        if self._textarea:
            self.champs[self._textarea] += data
        elif self._option_valeur is not None:
            self._option_valeur[2] += data

    def handle_endtag(self, tag):
        if tag == 'form' and self.dans:
            self.dans = False
        elif tag == 'select' and self._select:
            choisis = [o for o in self._options if o[1]] or self._options[:1]
            if choisis:
                valeur, _, texte = choisis[0]
                self.champs[self._select] = valeur if valeur is not None else texte.strip()
            self._select, self._options = None, []
        elif tag == 'option':
            self._option_valeur = None
        elif tag == 'textarea':
            self._textarea = None

def _formulaire(app_test, url, cible, **modifs):
    """Documentation retirée de la version publique."""
    page = app_test.get(url).get_data(as_text=True)
    lecteur = _Formulaire(cible)
    lecteur.feed(page)
    assert lecteur.champs, f"formulaire {cible} introuvable dans {url}"
    champs = {**lecteur.champs, **modifs}
    return {k: v for k, v in champs.items() if v is not None}
