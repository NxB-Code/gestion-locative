"""Documentation retirée de la version publique."""
from html.parser import HTMLParser

class _Formulaire(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self, repere):
        super().__init__()
        self.repere = repere
        self.dedans = False
        self.champs = {}
        self.noms = []

    def handle_starttag(self, balise, attrs):
        a = dict(attrs)
        if balise == 'form' and self.repere in (a.get('data-carte-formulaire') or ''):
            self.dedans = True
            return
        if not self.dedans or balise != 'input':
            return
        nom, genre = a.get('name'), (a.get('type') or 'text').lower()
        if not nom or genre in ('submit', 'button'):
            return
        self.noms.append(nom)
        if genre in ('checkbox', 'radio'):
            if 'checked' in a:
                self.champs[nom] = a.get('value', 'on')
        else:
            self.champs[nom] = a.get('value') or ''

    def handle_endtag(self, balise):
        if balise == 'form' and self.dedans:
            self.dedans = False

def _formulaire(html):
    f = _Formulaire('parametres-smtp')
    f.feed(html)
    f.champs.pop('csrf_token', None)
    return f
