# SG1 First Boot Desktop 0.2.31 · instrukcja instalacji

First Boot Desktop uruchamia się na komputerze i instaluje SG1 przez SSH na Raspberry Pi z działającym Raspberry Pi OS.

## 1. Wybierz ZIP dla komputera

| Komputer | Paczka |
|---|---|
| Windows 10/11 na procesorze Intel lub AMD | **Windows-x64.zip** |
| Windows on Arm, np. komputer ze Snapdragonem | **Windows-arm64.zip** |
| macOS 12 lub nowszy, Apple Silicon albo Intel | **macOS-universal.zip** |

W Windows typ systemu sprawdzisz w **Ustawienia → System → Informacje**. Rozpakuj cały ZIP przez **Wyodrębnij wszystkie** i uruchom **SG1 First Boot Desktop.exe**. Aplikacja potrzebuje Microsoft Edge WebView2 Runtime. Jeżeli go brakuje, zainstaluj **Evergreen Runtime** dla swojego systemu. Plik EXE tej wersji testowej jest bez podpisu wydawcy. [Microsoft Edge WebView2 Runtime](https://developer.microsoft.com/en-us/microsoft-edge/webview2/#download-section)

Na Macu rozpakuj ZIP, przenieś **SG1 First Boot Desktop.app** do **Aplikacji** i otwórz. Aplikacja ma podpis ad hoc i nie jest notaryzowana przez Apple. Jeśli macOS poprosi o dostęp do sieci lokalnej, jest on potrzebny do wyszukiwania Pi oraz połączenia przez SSH.

## 2. Przygotuj Raspberry Pi

1. W Raspberry Pi Imager zapisz Raspberry Pi OS Lite lub Desktop na karcie. Pi 3 i Pi 4 obsługują 32 lub 64 bity. Pi 5 wymaga 64 bitów.
2. Włącz SSH i utwórz konto `pi` z dostępem sudo. Skonfiguruj Wi-Fi albo podłącz Ethernet. Komputer i Pi powinny być w tej samej sieci lokalnej. Do instalacji pakietów Pi potrzebuje internetu.
3. Uruchom Pi, otwórz kreator i wybierz tryb. Przed pracą na istniejącej bramie zachowaj kopię poza kartą lub wykorzystaj osobną kartę do testów.

## 3. Przejdź przez kreator

| Tryb | Kiedy go użyć |
|---|---|
| **Nowa instalacja** | Świeża baza SG1 na przygotowanym Raspberry Pi OS. |
| **Migracja** | Przeniesienie tożsamości bramy v3 lub v4 na nową kartę. |
| **Odtworzenie** | Świeża baza SG1 i dane ze wskazanej kopii. RC4 obejmuje mapowanie z kopii oraz Subspace, jeśli było w niej zapisane. |
| **Naprawa** | Odtworzenie mapowania i tożsamości na istniejącym SG1 v4 z kopii RC4. |
| **Reinstalacja** | Zweryfikowana kopia RC4 przed wymianą SG1. Wybierz **Zachowaj dodatki i dane** albo **Czyste SG1**. |

Na ekranie celu kliknij **Skanuj sieć lokalną** lub wpisz IP ręcznie. Porównaj pokazany odcisk SSH z kluczem Pi. Odcisk Ed25519 na Pi odczytasz poleceniem `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Podaj dane logowania i potwierdź profil urządzenia. Gdy kreator widzi kilka urządzeń DHD, wskaż właściwy port.

Przed zatwierdzeniem przejrzyj **Podsumowanie**. W reinstalacji zobaczysz rozpoznane dodatkowe LED, wykryte dodatki, usługi i wpisy wymagające sprawdzenia. **Potwierdź i uruchom** rozpoczyna operację. Przy migracji i odtwarzaniu wyłącz starą bramę przed uruchomieniem nowej z tą samą tożsamością Subspace.

## 4. Zapisz log z testu

Przed rozpoczęciem na ekranie **Przygotowanie** zaznacz **Zbieraj log diagnostyczny tej instalacji**. Na ekranie **Postęp** kliknij **Zapisz log diagnostyczny**. Raport TXT można zapisać także po błędzie. Przeczytaj raport przed udostępnieniem, ponieważ może zawierać lokalne adresy lub ścieżki.

## Kod źródłowy i sumy

Paczka **kod-zrodlowy.zip** zawiera źródła Desktop, dołączony RC4, skrypty jego budowania, testy i instrukcję budowania. Osobny plik **SHA256SUMS** zawiera sumy ZIP-ów i tej instrukcji. Na Macu sprawdzisz je poleceniem `shasum -a 256 -c SHA256SUMS`. Na Windows możesz porównać hash pliku z wynikiem `Get-FileHash -Algorithm SHA256 <plik>`.

Reinstalacja i zapis plików na Pi rozpoczynają się po potwierdzeniu operacji w kreatorze.
