# Hik Gym Mobile Portal

`hik_gym_mobile_portal` ajoute une présentation de type application mobile au site Odoo 19 d'un centre sportif : navigation permanente en bas d'écran, accueil visiteur, accueil personnalisé du client, et pages simplifiées vers les fonctionnalités existantes.

Le module est **générique** : aucune couleur, aucun logo, aucun nom ni coordonnée de client n'est codé en dur. Tout vient du site Odoo (thème, logo, nom, société, coordonnées).

Version `19.0.1.1.0`.

## Principes

- **Couche de présentation uniquement.** Le module ne réimplémente aucune règle métier : réservations, capacités, abonnements, crédits, annulations et QR d'accès restent dans les modules existants. Il lit des champs et appelle des routes existantes.
- **Aucune dépendance vers un module métier.** Le module dépend seulement de `website`, `portal` et `auth_signup`. Les fonctionnalités sont détectées à l'exécution (présence du modèle, du champ, et configuration). Un module absent ne provoque ni erreur ni lien mort.
- **Aucun module existant modifié.** Aucune dépendance inverse vers `hik_access_control`, `hik_gym_management`, `hik_gym_courses` ou `hik_gym_coach_portal`.
- **Désactivé par défaut.** Après installation, le site reste inchangé tant que le portail n'est pas activé sur ce site.

### Pourquoi un seul module (et pas de modules complémentaires)

Les découpages proposés (`_fitness`, `_courses`, `_access`, `_subscription`) n'apportent ici aucun gain : chaque intégration tient en quelques lignes de détection et de lecture. Des modules complémentaires obligeraient à maintenir des dépendances et des `auto_install` supplémentaires, alors que la détection à l'exécution garantit déjà qu'une fonctionnalité absente n'apparaît pas. Si une intégration devient lourde (par exemple un écran de réservation complet), elle pourra être extraite dans un module dédié sans changer le socle.

## Navigation

La barre inférieure reste visible sur toutes les pages de l'application (`/hik-mobile/*` et pages du site en mode application), avec cinq entrées au plus :

| Entrée | Icône | Visible si |
|---|---|---|
| Accueil | maison | toujours |
| Réserver | calendrier + | Fitness ou cours disponibles |
| Mon accès | QR, au centre, mise en avant | client connecté et accès QR activé |
| Mes séances | calendrier avec coche | client connecté et réservations disponibles |
| Mon compte | utilisateur | client connecté |

Un visiteur voit « Connexion » à la place de « Mon accès », « Mes séances » et « Mon compte ». Une entrée indisponible est retirée et les autres se répartissent sur la barre. La barre respecte `env(safe-area-inset-bottom)` et le contenu n'est jamais masqué derrière elle.

## Fonctionnalités

| Écran | Route | Contenu |
|---|---|---|
| Accueil visiteur | `/hik-mobile` | logo, message, connexion, inscription (si autorisée), découverte, contact |
| Accueil client | `/hik-mobile` | en-tête compact, salutation personnalisée, actions rapides en grille de deux colonnes (Réserver le Fitness, Réserver un cours, Mon accès en accent, Mes séances, Acheter un pass ou des crédits), prochaine réservation, « Mes abonnements et crédits » (ex. « 39 crédits disponibles », pluriel géré) |
| Réserver | `/hik-mobile/book` | sélecteur Fitness / Cours collectifs (si les deux existent), pré-sélection selon l'action rapide (`?tab=courses` ou `?tab=fitness`), cours groupés par date (nom, heure, coach, places, action « Réserver » / « Inscrit » / « Complet ») |
| Mes séances | `/hik-mobile/reservations` | à venir / passées, Fitness et cours |
| Mon accès | `/hik-mobile/access` | ouvre la page QR existante (`/my/access-qr`) |
| Mon compte | `/hik-mobile/account` | sections avec icônes et chevrons : Mes réservations, Abonnements et achats, Mon profil, coordonnées du centre et contact, Se déconnecter |

Les anciennes routes `/hik-mobile/classic` et `/hik-mobile/app` (bascule supprimée) renvoient 404.

### Réutilisation

| Donnée | Source | Règle |
|---|---|---|
| Statut d'abonnement | `sale.order` (`is_subscription`, `subscription_state`, `next_invoice_date`, `end_date`) | « actif » seulement si l'état est en cours et la date de fin non dépassée |
| Crédits | `hik.gym.course.credit.allocation.available_credits` | valeur du ledger, non recalculée ; allocations non expirées de la société courante |
| Cours | `event.registration` (événement `is_gym_course`, créneau) | inscriptions actives, non annulées, société courante |
| Créneaux de cours | `event.slot` / `event.event` publiés | société courante, places restantes affichées |
| Fitness | `calendar.event` (`appointment_booker_id`, type lié à une salle `hik.gym.room`) | réservations du client, société courante |
| Annulation cours | `/my/courses/<id>` puis `/my/courses/<id>/cancel` (existant) | règles de délai du module cours |
| QR d'accès | `/my/access-qr` (existant) | aucun QR généré ni mis en cache par ce module |
| Factures, commandes, abonnements, profil | `/my/invoices`, `/my/orders`, `/my/subscriptions`, `/my/account` | pages natives |

## Détection des fonctionnalités

`website._hik_mp_features()` renvoie uniquement des booléens :

- `fitness` : au moins une salle `hik.gym.room` active et contrôlée, **et** le réglage « Réservations Fitness » est activé ;
- `courses` : le champ `event.event.is_gym_course` existe ;
- `reservations` : `fitness` ou `courses` ;
- `access` : le module d'accès existe et `hik.config.portal_qr_enabled` est vrai ;
- `subscriptions` : `sale.order` possède `is_subscription` et `subscription_state` ;
- `credits` : le modèle des allocations de crédits existe ;
- `shop` : `website_sale` est installé ;
- `invoices` : le modèle `account.move` existe ;
- `signup` : l'inscription est ouverte aux clients (`auth_signup`, périmètre B2C).

Les données personnelles ne sont calculées que pour le client connecté, à partir de `request.env.user.partner_id`. Aucune route n'accepte un identifiant de client, de réservation, de carte ou d'abonnement.

## Activation selon l'appareil

Le choix de l'écran se fait par **largeur d'écran, en CSS** (media queries), jamais par User-Agent et sans redirection :

| Réglage | Affichage |
|---|---|
| Smartphones uniquement (défaut) | largeur ≤ 767 px |
| Smartphones et tablettes | largeur ≤ 1024 px |
| Tous les appareils | toute largeur |

Les pages `/hik-mobile/*` utilisent toujours la mise en page application (colonne de 480 px centrée sur ordinateur), ce qui permet la recette sur ordinateur.

Sur la page d'accueil du site (`/`), l'écran d'accueil de l'application remplace le contenu vitrine sur les largeurs concernées. Les autres pages du site gardent leur contenu et reçoivent la barre de navigation.

Le cookie de session `hik_mp_app=1` (posé par une visite de `/hik-mobile`) **n'active jamais** l'interface mobile. Il sert seulement à afficher, sur les pages natives et hors des écrans configurés, un lien « Retour à mon espace » vers `/hik-mobile`. Il disparaît avec la session du navigateur : une visite ne modifie pas durablement le site classique.

### Pas de bascule vers le site classique

La bascule volontaire (« Site complet », « Revenir au site classique », « Version application ») est supprimée. Le comportement dépend uniquement de la configuration du portail et de la largeur de l'écran :

- portail activé : accueil mobile automatique sur les écrans concernés, site classique inchangé sur ordinateur, `/hik-mobile` toujours accessible ;
- portail désactivé : site identique à l'installation.

Le cookie `hik_mp_classic` des anciennes versions n'est plus lu : il ne peut plus masquer le portail. Les pages de l'application l'expirent au passage.

Les liens directs (connexion, paiement, confirmation, e-mails) ne sont jamais redirigés, et aucune redirection automatique n'existe : pas de boucle possible.

## Configuration (backend)

Site internet > Configuration > Paramètres > Website > bloc **Application mobile**. Ces réglages sont propres à chaque site (multi-website) :

- `hik_mp_enabled` : Portail mobile (défaut : désactivé) ;
- `hik_mp_devices` : Appareils concernés (`phone` par défaut, `tablet`, `all`) ;
- `hik_mp_show_fitness` : Réservations Fitness (défaut : affiché). Présentation uniquement : masque les entrées de réservation Fitness dans l'application, sans toucher aux règles de réservation ;

**Désactiver** : décocher « Portail mobile ». Le site redevient identique à l'installation, et `/hik-mobile` renvoie 404.

Les couleurs, le logo et le nom viennent du thème et des paramètres du site (variables de palette du thème `--o-color-1` puis `--primary`, avec repli neutre).

## Sécurité

- Routes `/hik-mobile/reservations`, `/access`, `/account` en `auth="user"`. Les autres en `auth="public"` et ne montrent aucune donnée personnelle.
- Les pages personnelles envoient `Cache-Control: no-store` : accueil `/hik-mobile` pour un client connecté, **page d'accueil du site `/` pour un client connecté** (surcharge de `website.index`), mes séances, mon accès.
- Aucun QR, token ou donnée personnelle n'est stocké dans `localStorage`, ni exposé dans une URL publique, ni mis en cache.
- Les lectures utilisent `sudo()` **uniquement** pour des tables que le portail ne peut pas lire directement (abonnements, allocations de crédits, inscriptions, rendez-vous, salles). Chaque lecture filtre explicitement sur le partenaire du client connecté **et** sur la société du site. Les coordonnées du centre (fiche société) sont lues en `sudo()` : ce sont des informations publiques du centre.
- Aucun QR d'accès n'est généré par ce module ; aucun droit HikCentral n'est créé ou modifié.
- Les formulaires du module n'existent pas : les actions (connexion, annulation, paiement) restent dans les écrans natifs et leurs contrôles CSRF.

## Dépendances

- Obligatoires : `website`, `portal`, `auth_signup` (tous natifs Odoo 19).
- Optionnelles (détectées, jamais requises) : `hik_gym_management`, `hik_gym_courses`, `hik_access_control`, `sale_subscription`, `website_sale`, `account`.

## Tests

Tests automatisés : `tests/test_mobile_portal.py` (38 tests) et `tests/test_mobile_portal_isolation.py` (16 tests).

- Configuration par site, scope, cookie `hik_mp_app` (lien de retour seulement), cookie `hik_mp_classic` sans effet, en-tête (logo et profil seulement), mode édition, accueil, navigation adaptative (visiteur, client, fonctionnalités partielles, entrée centrale) ;
- cloisonnement entre deux clients et entre sociétés (`test_mobile_portal_isolation.py`) : abonnements, crédits, réservations cours et Fitness, statut « Inscrit », QR codes (la photo du QR d'un autre client renvoie 404 et n'est pas listée), avec témoin positif pour chaque cas ;
- absence de la bascule : routes `/classic` et `/app` en 404, aucune entrée « site complet » ou « site classique » sur l'accueil visiteur et dans Mon compte ;
- navigation conservée sur une page native après une visite de `/hik-mobile`, sans redirection ;
- détection des fonctionnalités (booléens uniquement), réglage « Réservations Fitness », partenaire sans données, accueil visiteur sans donnée personnelle, sélection par onglet ;
- données : cloisonnement par partenaire et société, pluriel des crédits, forme des créneaux de cours ;
- HTTP : 404 quand désactivé, pages personnelles protégées, bascule sans boucle de redirection, `no-store` sur `/` et sur l'accueil client, pages du compte, navigation visible sur `/hik-mobile` sur ordinateur, réservation selon les fonctionnalités.

Résultat du dernier passage : **0 échec, 0 erreur sur 54 tests** (base de développement de test).

Exécution sur une base de développement existante (aucune base créée) :

```bash
odoo -d <base_de_developpement> --addons-path=<addons Odoo>,<dossier addons> \
     -u hik_gym_mobile_portal --test-enable --test-tags /hik_gym_mobile_portal \
     --stop-after-init --http-port=<port_libre>
```

`--http-port` doit être un port libre, distinct de celui du serveur en service, requis par les tests HTTP.

## Limites connues

- **Redémarrage du service** : après modification du code Python, le service Odoo doit être redémarré (`systemctl restart odoo`) pour charger le nouveau code. Sans redémarrage, les pages du site renvoient une erreur 500 (signature de `_hik_mp_layout_state` différente de la vue en base).
- **Colonne orpheline** : la colonne `hik_mp_allow_classic` de la table `website` reste en base sur les installations de 19.0.1.1.0 ; le champ n'existe plus dans le code et elle n'a aucun effet. Une migration pourra la supprimer si besoin.
- **Ordinateur après visite de l'application** : dans la session du navigateur, les pages natives affichent un lien « Retour à mon espace » (cookie de session `hik_mp_app`). Le site classique reste identique, sans barre ni menu ajouté ; le lien disparaît à la fermeture du navigateur.
- **Pages existantes** : « Mon accès », « Mes cours » et les pages de commande ou de facture ouvrent les pages portail natives, non redessinées pour le mobile.
- **Annulation Fitness** : le lien mène à « Mes rendez-vous » (portail natif) ; le module n'ajoute aucune règle d'annulation.
- **Textes** : les libellés sont en français dans le code source (pas de traduction `fr_BE` séparée à maintenir).
- **PWA, cache hors ligne, notifications** : hors périmètre, comme demandé.

## Versions

- `hik_gym_mobile_portal` : `19.0.1.1.0`
- Modules existants modifiés : aucun.
