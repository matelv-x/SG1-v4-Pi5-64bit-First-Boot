# SG1 First Boot Pi 3/4/5 RC4

RC4 instaluje podstawowy SG1 4.0.0a24 na uruchomionym Raspberry Pi OS. Warianty Lite i Desktop korzystają z tych samych trybów migracji. Przygotuj Wi-Fi lub Ethernet, konto `pi` i dostęp SSH w Raspberry Pi Imager. Instalator uruchamiaj z katalogu poza `/home/pi/sg1_v4`.

| Tryb | Kiedy go użyć | Co robi |
|---|---|---|
| `--migrate KATALOG` | Nowa karta, świeży Raspberry Pi OS | Instaluje SG1 i przenosi dane bramy z pakietu RC4. |
| `--restore KATALOG` | Ponowna instalacja SG1 po awarii lub na zastępczej karcie | Instaluje świeżą bazę SG1, zachowuje dotychczasowe katalogi aplikacji i środowiska Pythona z datą, odtwarza dane z kopii. Obsługuje również starszą kopię RC3. |
| `--repair KATALOG` | SG1 v4 jest już zainstalowany, ale brakuje adresu, mapowania lub Subspace albo mają błędne wartości | Przywraca tylko lokalny adres, mapowanie chevronów i Subspace. Przed zapisem zachowuje poprzednie pliki w `/var/backups/sg1-repair-…`. |

## 1. Eksport ze starej karty

Jeśli przenosisz Subspace, do eksportu i weryfikacji potrzebne jest narzędzie `wg` z pakietu `wireguard-tools`. Na starej, bezczynnej bramie zatrzymaj SG1 oraz działające usługi Spoken Messages, VPN sender i `stargate_white`. W starym v3 zakończ także proces SG1 uruchamiany z konsoli. Użyj jednego polecenia zgodnego z wersją starej instalacji.

```sh
sudo python3 install/gate_transfer.py export-v3 /var/backups/sg1-migracja
sudo python3 install/gate_transfer.py export-v4 /var/backups/sg1-migracja
```

Jeśli stara karta jest zamontowana pod Linuksem jako dodatkowy dysk, przekaż ścieżkę do **partycji głównej** przez `--source-root /mnt/stara-karta`. Możesz też użyć katalogu, do którego skopiowano pliki z zachowaniem ich struktury. V3 czyta `/home/sg1/sg1/stargate_address.py` i `chevrons.py`. V4 czyta `/home/pi/sg1_v4`, a bazy znanych dodatków również z `/var/lib`. Dla v4 spoza First Boot bez zapisanego profilu domyślny jest `original`. Dla zewnętrznej instalacji z serwami podaj jej jawny `--profile servo_motorhat` albo `--profile servo_tmc2209`.

Pakiet zawiera klucz prywatny Subspace, jeśli źródło korzysta z Subspace. Eksport wymaga katalogu z uprawnieniami `0700`, a pliki mają `0600`. Przenieś pakiet prywatnym, szyfrowanym kanałem i zachowaj właściciela `root` oraz tryby plików na celu, np. w archiwum tar przez SSH. Nie zapisuj kopii klucza w repozytorium ani na udziale z publicznym odczytem. Sam ZIP instalatora nie zawiera danych żadnej bramy.

Jeśli stary plik `subspace.conf` nie ma przydzielonego adresu, dodaj do eksportu `--subspace-ip TWOJ_PRZYDZIELONY_ADRES`. RC4 sprawdza zgodność kluczy przez `wg pubkey`, normalizuje plik konfiguracji i zachowuje ten sam adres Subspace. Konfiguracje z poleceniami `PreUp`, `PostUp`, `PreDown` lub `PostDown` wymagają ręcznego przeglądu i migracji. Brama lokalna bez Subspace może mieć pakiet bez danych WireGuard.

## 2. Instalacja, odtworzenie albo naprawa

Przykłady dla 3× Motor HAT. Wybierz właściwy tryb i profil.

```sh
sudo bash install.sh --migrate /var/backups/sg1-migracja --keep-hostname --hardware-profile original
sudo bash install_desktop.sh --restore /var/backups/sg1-migracja --keep-hostname --hardware-profile original
sudo bash install.sh --repair /var/backups/sg1-migracja --hardware-profile original
```

Do odtwarzania na istniejącym systemie zatrzymaj wymienione usługi SG1. Jeżeli kopia zawiera Subspace, zatrzymaj także istniejący interfejs Subspace. Jeżeli łączysz się z bramą przez Subspace, najpierw przejdź na połączenie lokalne. W przypadku starszego tunelu uruchomionego ręcznie interfejs może wymagać zatrzymania przez `wg-quick down subspace`.

RC4 odtwarza `/etc/wireguard/subspace.conf`, `privatekey` i `publickey` oraz włącza `wg-quick@subspace.service` na kolejny rozruch. Migracja i odtworzenie z pakietu RC4 nie uruchamiają bramy w trakcie instalacji. **Wyłącz starą bramę przed uruchomieniem nowej z tą samą tożsamością.** Po starcie sprawdź nazwę, lokalny adres, klucz publiczny, IP i stan ONLINE w Subspace oraz działanie fizycznych chevronów.

## Zakres przenoszenia

RC4 dla 3× Motor HAT przywraca białą diodę kalibracyjną BCM24, jeśli sprawdzony sterownik z kopii zawiera obsługiwaną metodę `get_calibration_led()`. Wystarczy kopia utworzona aktualnym RC4 albo kopia 0.2.28, która zawiera `hardware/original-chevron-driver.txt`. Dioda jest aktywna stanem wysokim i przy pierwszym użyciu zostaje zainicjalizowana jako zgaszona. Instalator zgłasza konflikt z zajętym BCM24 lub aktywnym albo włączonym w autostarcie White-LED-Watcherem. Pozostałe lokalne zmiany kodu pozostają w prywatnej kopii do przeglądu. Kopia bez danych diody nie powoduje jej doinstalowania.

### Przywrócenie białej diody po czystej instalacji

1. Użyj Desktop 0.2.29 i trybu **Restore** na świeżym Raspberry Pi OS. Wybierz kopię RC4 i profil **3 × Motor HAT**. Jeśli SG1 już działa na nowej karcie i chcesz odtworzyć tożsamość oraz mapowanie bez ponownej wymiany aplikacji, użyj **Repair**.
2. Gdy masz tylko folder `sg1_v4` z BackupUSB, przygotuj na komputerze z Linuksem kopię tego drzewa pod `/mnt/odzysk/home/pi/sg1_v4`. Jeśli masz także pliki Subspace, umieść ich kopie pod odpowiadającą ścieżką `/mnt/odzysk/etc/wireguard`. Wyeksportuj pakiet poleceniem `sudo python3 install/gate_transfer.py export-v4 /var/backups/sg1-migracja --source-root /mnt/odzysk --profile original`. W Desktop wybierz kopię w katalogu na Pi albo archiwum tar tego katalogu. Sam folder aplikacji nie zawiera tożsamości Subspace.
3. W raporcie operacji sprawdź `Verified calibration LED: BCM24 (active high, initially off).` oraz mapę szewronów. White-LED-Watcher jest osobnym dodatkiem. Przed włączeniem którejkolwiek integracji potwierdź, która z nich ma sterować BCM24.

Starsza kopia RC3 bez mapy wymaga osobnego źródła, np. eksportu aktualnym RC4 ze zamontowanej starej karty.

- **V3, 3× Motor HAT.** RC4 odczytuje znane deklaracje Pythona bez wykonywania plików. Wyjścia silników używane przez chevrony 1–7 są przekładane na kanały v4. Chevrony 8 i 9 zachowują LED i symulowany napęd, zgodnie z działaniem v3 przy połączeniu przychodzącym. Fizyczne piny LED są zachowane, a kanały niewykorzystywane pozostają symulowane. Własne wpisy `fan_gates` trafiają do książki adresowej v4. Opcjonalny stary `sg1.log` pozostaje w pakiecie jako archiwum.
- **V4, 3× Motor HAT.** RC4 przenosi numerację kanałów i rozpoznawane indywidualne przypisania GPIO w oryginalnym sterowniku, w tym realne LED na kanałach 8 i 9. Obsługuje też rozpoznawane przypisania wyjść Motor HAT. Zmienia tylko odpowiednie wpisy LED i silników w sterowniku. Nietypowe sterowniki, np. z wyliczanym mapowaniem GPIO, wymagają ręcznego przeniesienia.
- **V4, serwa.** RC4 przenosi kanały PCA9685 i przypisania LED GPIO w znanym układzie sterownika. Przy migracji lub odtworzeniu profilu TMC2209 zachowuje też jego znane ustawienia i odrzuca konflikt GPIO między LED i sterownikiem krokowym.
- **Odtwarzanie bazy.** V4 zachowuje lokalny adres, obsługiwane ustawienia SG1, kalibrację i historię dostępną w plikach SG1. Dodatki, ich ustawienia i bazy zgromadzone w kopii instaluje się i odtwarza osobno. Wi-Fi, klucze SSH, Cloudflare oraz inne tunele VPN konfiguruje się osobno w Raspberry Pi OS. Starsza kopia RC3 może odtworzyć tylko dane, które zawiera. Do przeniesienia Subspace wykonaj eksport RC4.
- **Naprawa.** Zachowuje istniejący kod i dane dodatków, pozostałe wpisy książki adresowej oraz ustawienia spoza zakresu naprawy. Uszkodzony plik adresu lub mapowania może zostać odbudowany na podstawie wzorca v4 i zapisanej kopii. Gdy istniejącego sterownika nie da się bezpiecznie zinterpretować, użyj odtworzenia świeżej bazy z zachowaniem jego kopii.

Instrukcja odniesienia: [SG1 v3.x → v4](https://github.com/jonnerd154/StargateProject-software/blob/master/UPGRADING_FROM_V3.X.md).
