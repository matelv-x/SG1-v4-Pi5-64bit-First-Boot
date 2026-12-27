# First Boot RC3 · czysta brama SG1 4.0.0a24

Pakiet do uruchomienia po pierwszym starcie Raspberry Pi OS. Na karcie przygotowanej w Raspberry Pi Imager skonfiguruj użytkownika pi, kraj, sieć i klucz SSH. Zostaw kabel do chwili potwierdzenia niezależnego logowania. Rozpakuj archiwum poza /home/pi/sg1_v4. Wybierz jeden instalator.

    sudo bash install.sh --keep-hostname
    sudo bash install_desktop.sh --keep-hostname --no-start

Dostępne są Pi 3 i 4 z armhf lub arm64 oraz Pi 5 z arm64. Instalator uniwersalny pozwala wybrać sprzęt. Tylko wybrany sterownik trafia do aplikacji. Pierwsza opcja obsługuje trzy Motor HAT, druga jeden Motor HAT z serwami, trzecia TMC2209 z serwami. Parametr --hardware-profile auto wymaga jednoznacznego wyniku I²C. STEP/DIR wymaga jawnego wyboru. Dodatkowe kontrolery na adresach innego wariantu zatrzymują instalację. Przed uruchomieniem mechaniki sprawdź okablowanie, adres i kalibrację. Lite włącza usługę przy następnym rozruchu. Na Desktop bez --no-start usługa startuje od razu.

RC3 uruchamia standardowy interfejs SG1. Nie instaluje Retro, Stellara, Silence, Spoken Messages ani innych rozszerzeń. Nie pyta o prywatne repozytoria. Automatyczne zastępowanie kodu przez aktualizator Git jest wyłączone w tej dystrybucji ZIP. Ustawienia systemowe i usługi obecne wcześniej na karcie nie są czyszczone. Do czystej instalacji użyj świeżego Raspberry Pi OS.

## Kopie i rozbudowa

Instalacja z --restore KATALOG przywraca znane ustawienia bazy, adres, kalibrację i historię połączeń. Osobne pliki oraz bazy dodatków zostają w kopii. Zachowaj ją do czasu instalacji odpowiednich rozszerzeń. Polecenie restore-base przywraca samą bazę. Starsze polecenie restore służy do pełnego odtworzenia danych na zgodnej instalacji z tymi samymi dodatkami. Nie używaj go na czystej bazie. Nie przenoś pełnych plików konfiguracyjnych między wariantami sprzętu.

Po pierwszym poprawnym uruchomieniu i nadaniu adresu zatrzymaj bezczynną bramę. Przed dodaniem rozszerzeń wykonaj prywatną kopię danych i kopię całej karty. Skrypt gate_data.py nie kopiuje systemu operacyjnego ani kluczy sieciowych.

    sudo python3 install/gate_data.py backup /var/backups/sg1-rc3-base
    sudo python3 install/gate_data.py verify /var/backups/sg1-rc3-base

Stellar i inne dodatki instaluje się oddzielnie w /home/pi/sg1_v4. Wersja Stellar 1.5.48 wymaga na czystej bramie osobnej poprawki rozpoznawania końca metody w pliku stargate_address_manager.py. Nie uruchamiaj niepoprawionego instalatora tej wersji na czystej bazie. Nie łącz osobnego Silence Mode z Retro Visuals udostępniającym własny przełącznik.
