# Audit du format de `ps4-live-share.elf` (clang 18.1.8)

Fichier audité : `emitter/build/ps4-test-kit/3-ps4-live-share.elf`,
SHA-256 `a20b3c033ba8774b1fd1e6e7994ae30fe425330f6fd3389168dee88511e1685c`.
Tout a été vérifié sur le PC. **Rien n'a tourné sur une PS4.**

## Ce qu'attend le chargeur

Sources lues : `elfldr.c` (ps4-payload-dev/elfldr) ainsi que `crt.c`, `rtld.c` et le script
d'édition de liens `elf_x86_64.x` du SDK.

- **elfldr** refuse le fichier si le magique `\x7fELF` manque ou si un segment dépasse la
  taille du fichier.
  - Il accepte le type **ET_DYN** ou ET_EXEC. Avec ET_DYN, il choisit lui-même l'adresse
    de chargement.
  - Il ne copie que les segments `PT_LOAD` et n'applique que les relocations
    `R_X86_64_RELATIVE` des sections `SHT_RELA`. Les en-têtes de section sont donc
    nécessaires : il ne faut pas les supprimer du fichier.
- **crt1.o / rtld** (lié dans le payload) prend la suite :
  - il met la BSS à zéro ;
  - il ouvre les `DT_NEEDED`. `libkernel*` et `libSceLibcInternal` sont déjà chargés,
    `libSceNet` est chargé par le gestionnaire de modules du système (0x8000001c) ;
  - il résout chaque symbole **par son nom** dans toutes ces bibliothèques ;
  - il gère les relocations `GLOB_DAT`, `JMP_SLOT`, `64` et `RELATIVE`.
- Un ELF64 « PIE » ET_DYN x86-64 System V est donc **le format normal** d'un payload de ce
  SDK. Ce n'est pas un SELF signé par Sony.

## Mesures

| | émetteur | PBS | hello_world (SDK) |
| --- | --- | --- | --- |
| e_ident | `7f 45 4c 46 02 01 01 00…` | identique | identique |
| Classe / octets / OS-ABI | ELF64 / petit-boutiste / System V 0 | identique | identique |
| Type / machine | ET_DYN / x86-64 | identique | identique |
| Point d'entrée = `_start` du crt | oui (0x8f40) | oui | oui |
| Segments | 3 LOAD (RWX, RW, RW) + DYNAMIC, alignés à 0x4000 | même schéma | même schéma |
| Sections RELA | 1 (`.rela.dyn`) | 1 | 1 |
| Relocations | 58 GLOB_DAT, 27 RELATIVE | 87 / 68 | 2 / 10 |
| DT_NEEDED | libkernel_web, libSceLibcInternal, libSceNet | identiques | identiques |
| TLS, `__stack_chk`, `__tls_get_addr` | aucun | aucun | aucun |
| AVX / AVX-512 | 0 instruction (cible CPU `x86-64` de base) | 0 | 0 |
| `syscall` directs | 5 (ceux du crt) | 24 | 5 |
| Zone mémoire réservée | **9,52 Mio** (BSS 9,4 Mio) | 0,92 Mio | 0,08 Mio |
| Contrôle d'elfldr simulé | OK | OK | OK |
| Compilateur / éditeur de liens | clang 18.1.8 / LLD 18.1.8 | identique | identique |

Options de compilation réellement appliquées par `orbis-clang` (relevées avec `-###`) :
- `-triple x86_64-scie-ps4 -target-cpu x86-64` ;
- `-mrelocation-model pic -pic-level 2` ;
- `-fno-plt -femulated-tls` ; pas de protecteur de pile.

`ps4/build.sh` compile avec `orbis-clang`. Il lie avec exactement les arguments qu'`orbis-clang`
passe à `orbis-ld`, vérifiés avec `-###`. Aucune erreur trouvée, donc pas de recompilation.

## Imports

- **Tous présents en 9.00.** Les 58 imports sont tous exportés par les trois bibliothèques
  du firmware **9.00** : listes d'exports relevées sur console, base publique `idc/ps4libdoc`,
  qui s'arrête à 9.00. Il en va de même pour les 87 de PBS et les 2 de hello_world.
- **Partagés avec PBS.** 33 des 58 sont aussi utilisés par PBS.
- **Origine des autres.**
  - Ceux qui viennent du `libc.a` du SDK : `getaddrinfo` (résolution par `sceNetResolver*`),
    `getifaddrs`, `strdup`, `strtol`…
  - Ceux qui viennent de nos sources : `connect`, `getsockopt`, `fcntl`, `fgets`, `remove`…
- **Hasard cryptographique.** Il vient de `sysctl(KERN_ARND)`, puis de `/dev/urandom` si ce
  premier moyen échoue. Si les deux échouent, SRT refuse de se connecter plutôt que de
  chiffrer avec un mauvais hasard.

## Ce qui n'est pas confirmé

- **Les symboles en 14.00** : aucune liste d'exports publique n'existe pour cette version.
  Une absence se verrait au lancement : rtld écrit `klog_libload_error` ou une erreur de
  symbole dans `/dev/klog`, et le payload s'arrête sans rien faire.
- **Le chargeur de GoldHEN (9090)** : on ne sait pas s'il charge un ELF de la même façon
  qu'elfldr. Le protocole valide d'abord le chargeur avec hello_world.
- **Les 9,5 Mio de mémoire statique** : 9,3 Mio viennent du tampon de retransmission SRT
  (4096 paquets, environ 4 s à 10 Mb/s). Le chargement fait copier toute cette zone par
  elfldr. Rien n'indique que c'est trop, mais ce n'est pas mesuré sur la console.
- **L'écriture dans `/data/ps4-live-share/`** et le comportement réseau réel sur la console.
