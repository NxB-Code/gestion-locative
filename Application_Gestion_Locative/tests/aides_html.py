"""Documentation retirée de la version publique."""
from html.parser import HTMLParser

BALISES_A_CONTENU_BRUT = ('script', 'style')

class _LecteurDeScripts(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.trouves = []
        self._courant = None

    def handle_starttag(self, tag, attrs):
        if tag == 'script' and self._courant is None:
            self._courant = (dict(attrs), [])

    def handle_data(self, data):
        if self._courant is not None:
            self._courant[1].append(data)

    def handle_endtag(self, tag):
        if tag == 'script' and self._courant is not None:
            attributs, morceaux = self._courant
            self.trouves.append((attributs, ''.join(morceaux)))
            self._courant = None

    def verifier_fermeture(self):
        if self._courant is not None:
            raise ValueError('<script> non fermé')

def scripts(html):
    """Documentation retirée de la version publique."""
    lecteur = _LecteurDeScripts()
    lecteur.feed(html)
    lecteur.close()
    lecteur.verifier_fermeture()
    return lecteur.trouves

class _RepererLesBlocs(HTMLParser):
    """Documentation retirée de la version publique."""

    def __init__(self, html, balises, commentaires):
        super().__init__(convert_charrefs=False)
        self._html = html
        self._balises = balises
        self._commentaires = commentaires

        self._debuts_de_ligne = [0]
        for position, caractere in enumerate(html):
            if caractere == '\n':
                self._debuts_de_ligne.append(position + 1)
        self.blocs = []
        self._ouvert = None
        self._commentaire = None

    def _position(self):
        ligne, colonne = self.getpos()
        return self._debuts_de_ligne[ligne - 1] + colonne

    def _evenement(self):

        if self._commentaire is not None:
            self.blocs.append((self._commentaire, self._position()))
            self._commentaire = None

    def handle_starttag(self, tag, attrs):
        self._evenement()
        if self._ouvert is None and tag in self._balises:
            self._ouvert = (tag, self._position())

    def handle_endtag(self, tag):
        self._evenement()
        if self._ouvert is not None and tag == self._ouvert[0]:

            fin = self._html.index('>', self._position()) + 1
            self.blocs.append((self._ouvert[1], fin))
            self._ouvert = None

    def handle_comment(self, data):
        self._evenement()
        if self._commentaires and self._ouvert is None:
            self._commentaire = self._position()

    def handle_data(self, data):
        self._evenement()

    def handle_entityref(self, name):
        self._evenement()

    def handle_charref(self, name):
        self._evenement()

    def handle_decl(self, decl):
        self._evenement()

    def handle_pi(self, data):
        self._evenement()

    def unknown_decl(self, data):
        self._evenement()

    def terminer(self):
        if self._ouvert is not None:
            raise ValueError('<%s> non fermé' % self._ouvert[0])
        if self._commentaire is not None:
            self.blocs.append((self._commentaire, len(self._html)))
            self._commentaire = None

def _un_espace(bloc):
    return ' '

def sans_elements(html, balises=('script',), commentaires=False, remplacement=_un_espace):
    """Documentation retirée de la version publique."""
    balises = tuple(balise.lower() for balise in balises)
    for balise in balises:
        if balise not in BALISES_A_CONTENU_BRUT:
            raise ValueError('balise non admise : %r (seules %s le sont)' % (balise, ', '.join(BALISES_A_CONTENU_BRUT)))
    reperage = _RepererLesBlocs(html, balises, commentaires)
    reperage.feed(html)
    reperage.close()
    reperage.terminer()
    morceaux = []
    curseur = 0
    for debut, fin in reperage.blocs:
        morceaux.append(html[curseur:debut])
        morceaux.append(remplacement(html[debut:fin]))
        curseur = fin
    morceaux.append(html[curseur:])
    return ''.join(morceaux)

def sans_scripts(html):
    """Documentation retirée de la version publique."""
    return sans_elements(html)
