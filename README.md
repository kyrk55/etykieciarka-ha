# Etykieciarka dla Home Assistant

Drukowanie na termicznych drukarkach etykiet TSPL (Xprinter i zgodne) po sieci, port 9100.
Port programu `etykieciarka.py` z Tkintera: ten sam renderer, ten sam format szablonów JSON, więc pliki działają w obu.

- karta Lovelace z pełnym edytorem: elementy (tekst, obraz, ramka, linia, kod kreskowy, QR), przeciąganie i skalowanie na podglądzie, strzałki (Shift = 0,1 mm), Cofnij/Ponów (Ctrl+Z / Ctrl+Y), Ctrl+S, numeracja `{nr}`, `{nr:04}`, `{data}`, `{czas}` i własne pola `{nazwa}`
- szablony trzymane w HA, wgrywane z pliku JSON albo z repozytorium GitHub
- adres drukarki jako IP albo nazwa (np. `XP-C0C2CA`), wyszukiwanie drukarek w sieci
- sensor statusu, przycisk kalibracji, usługi do automatyzacji

## Instalacja

1. HACS → trzy kropki → Własne repozytoria → `https://github.com/kyrk55/etykieciarka-ha`, typ **Integracja**.
2. Pobierz **Etykieciarka**, zrestartuj HA.
3. Ustawienia → Urządzenia i usługi → Dodaj integrację → **Etykieciarka** → „Podaj adres” albo „Szukaj w sieci”.
4. Na dashboardzie dodaj kartę:

```yaml
type: custom:etykieciarka-card
# opcjonalnie:
# drukarka: Xprinter        # nazwa lub entry_id, gdy drukarek jest kilka
# szablon: Przyklad         # szablon otwierany na starcie
```

Karta rejestruje się sama, nie trzeba dodawać zasobu w ustawieniach dashboardu. Najlepiej wygląda na widoku typu „Panel” albo jako karta na pełną szerokość.

## Adres po nazwie

Nazwa jest najpierw rozwiązywana przez system (DNS routera, mDNS `.local`). Jeśli to się nie uda, a nazwa kończy się sześcioma znakami szesnastkowymi (jak `XP-C0C2CA`), integracja przeszukuje lokalną podsieć /24 i szuka urządzenia z otwartym portem, którego MAC kończy się tymi znakami. Znaleziony adres jest zapamiętywany i przy kolejnych wydrukach sprawdzany jako pierwszy.

Szukanie po MAC zakłada, że końcówka nazwy to końcówka MAC drukarki. Sprawdź to na wydruku autotestu drukarki. Wymaga też, żeby kontener HA widział sieć lokalną (`network_mode: host`).

## Szablony z GitHuba

W opcjach integracji ustaw adres, np. `https://github.com/kyrk55/etykieciarka-ha/tree/main/szablony` (może być repo, katalog albo pojedynczy plik `.json`). Dla prywatnego repo wpisz token z uprawnieniem do odczytu zawartości. Import z karty (przycisk **GitHub**) albo usługą `etykieciarka.importuj_z_github`. Szablon o tej samej nazwie jest nadpisywany.

## Czcionki

Kontener Home Assistanta nie ma czcionek Windows ani nawet zwykłych czcionek systemowych. Przy pierwszym uruchomieniu integracja sama pobiera do `config/etykieciarka/czcionki/pobrane` darmowe kroje (licencja OFL) o takich samych wymiarach jak czcionki Windows i podstawia je pod ich nazwy:

| W szablonie | Podstawiany krój |
|---|---|
| `calibri`, `calibrib`, `calibrii`, `calibriz` | Carlito |
| `arial`, `arialbd`, `ariali`, `arialbi` | Arimo |
| `times`, `timesbd`, `timesi`, `timesbi` | Tinos |
| `cour`, `courbd`, `couri`, `courbi` | Cousine |

Pliki są pobierane z repozytorium Google Fonts (przypięty commit, połączenie HTTPS) i sprawdzane sumą SHA-256. Dzięki temu szablony zrobione w programie na PC mają w HA polskie znaki i ten sam układ.

Żeby mieć krój identyczny co do piksela, wgraj oryginalny plik (np. `calibri.ttf` i `calibrib.ttf` z `C:\Windows\Fonts`) przyciskiem **Wgraj czcionkę** przy elemencie tekstowym. Wgrany plik ma pierwszeństwo przed zamiennikiem. Wymaga to konta administratora. Pozostałe kroje wgrywa się tak samo.

## Usługi

```yaml
action: etykieciarka.drukuj
data:
  szablon: Przyklad
  kopie: 5
  numer_start: 100
  zmienne:
    klient: Kowalski
```

```yaml
action: etykieciarka.drukuj_tekst
data:
  tekst: "<b>Słoik</b><br>{data}"
  pismo_mm: 5
```

Pozostałe: `etykieciarka.drukuj_json` (szablon podany wprost), `etykieciarka.kalibruj`, `etykieciarka.importuj_z_github`. Pole `drukarka` (nazwa, adres albo entry_id) wybiera drukarkę, bez niego używana jest pierwsza.

## Ograniczenia

- Pojedyncza wiadomość websocket HA ma limit 4 MB, więc plik JSON wgrywany z dysku z wieloma osadzonymi obrazami musi się w nim zmieścić. Obrazy wgrywane w karcie są pomniejszane do 900 px i nie mają tego problemu.
- TSPL nie pozwala odczytać z drukarki ustawień SIZE, GAP, DENSITY, SPEED, więc trzyma je szablon.
- Status drukarki jest odpytywany co 60 s (do zmiany w opcjach). Jeśli drukarka źle znosi połączenia w trakcie druku, zwiększ interwał.

## Testy

```
pip install -r requirements_test.txt
pytest
```
