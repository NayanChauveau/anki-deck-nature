# Ranking of candidates

`make propose` suggests, for a region and a group, species to place in a level.

## Formula

`score = common countries × log10(1 + observations in Europe)`

- A country is « common » for a species when both of the following conditions are true (see « Common countries » below): at least 20 research-grade observations (threshold `COMMON_THRESHOLD`), and a share of the country's observations at least equal to 7% (`RELATIVE_SHARE`) of the species' reference share.
- The observations in Europe come from the whole region, excluding captive individuals.

## Common countries

The threshold of 20 observations alone also counts the countries that observe a huge amount: the hooded crow, very present in the east, ended up « common » in France, Spain or the Netherlands, where a few individuals are enough to pass 20 observations. So the rule takes the country's observation effort into account.

For a species and a country:

- `share = observations of the species in the country / observations of the country`, where the country total is the number of research-grade, non-captive observations, **all taxa combined**;
- the species' `reference` = **median of its 3 best shares** among the countries whose total reaches `MIN_COUNTRY_TOTAL` (500,000). Small countries (Faroe Islands, Isle of Man, Vatican…) are judged but never used to build the reference: otherwise a huge share on few observations would crush all the other countries (this is what removed the hooded crow from Germany or Poland). If no country reaches the minimum total, all countries are used;
- the country is common if `observations ≥ COMMON_THRESHOLD` (20) **and** `share ≥ RELATIVE_SHARE (0.07) × reference`.

Calibration (real counts, `tests/fixtures/country_effort.json`, test `tests/test_country_rule.py`): with `MIN_COUNTRY_TOTAL` = 500,000, every value of `RELATIVE_SHARE` from 0.04 to 0.11 respects the reference cases; we take 0.07, in the middle. « Country share / reference » ratio: the expected countries are at 0.12 or more (Czech Republic for the crow: 0.12; France for the oak: 0.14), the countries to exclude at 0.04 or less (France for the crow: 0.04).

A single function (`common_countries`, in `nature/fetch.py`) applies the rule; `make fetch`, `make propose` and `make release-check` use it, with no duplication. The country totals cost one request per country (`GET /v1/observations?place_id=…&quality_grade=research&captive=false&per_page=0`, reading `total_results`), made only once per run. A country with no observations at all is never common. Testable pure function: `select_common`.

### Editorial correction: `countries`

YAML trap: an unquoted `no` (Norway) is read as the boolean false. In `native_in` and `countries.exclude/include`, write the codes in quotes (`"no"`); otherwise loading refuses, naming the file and the entry.

An entry can correct the computed list: `countries: {exclude: [codes], include: [codes]}` (both lists are optional). `exclude` removes countries from the list; `include` adds some (a country added without presence on iNaturalist gets 0 observations, and is « introduced » only if the data say so, with `native_in` always taking precedence). The codes must exist in the species' region and cannot be in both lists. The correction applies where the catalog is built (`make fetch`) and in the comparison of `make release-check` (no false `countries-changed`). `make recountry` reapplies it to `data/catalog.yml` offline (with `native_in`: an « introduced » flag on a listed country becomes false), from the counts already stored; if you remove an exclusion, you need a `make fetch`, because the excluded countries are not kept. `make validate` reports « catalogue périmé, lancer make fetch » (stale catalog, run make fetch) when the catalog does not match the corrections.

## Batch of candidates

The batch is no longer only the top of the region: it is the **union** of
(a) the `limit` most observed species of the region (200 by default) and
(b) the `per_country` most observed species of the group in **each country** of the region
(30 by default). The top of the region alone left out species that are very common in the south but
less photographed overall (for example *Quercus ilex*): a bias towards the north-west, against
the anti-goal of the spec (§ 2). All the species in the batch are then scored with the same
formula; a species appears in it only once.

Requests (for N countries, a batch of P species, E species added by the countries), all bounded and
grouped:

- 1 for the top of the region;
- N for the tops per country (`taxon_id` = taxa of the group, `per_page` = `per_country`);
- ⌈E / 100⌉ for the Europe totals of the added species;
- N × ⌈P / 100⌉ to count the common countries, plus N for the country totals;
- ⌈P / 30⌉ for the names.

With about 50 countries and P around 500, that makes a few hundred requests: count on
about ten minutes at the allowed rate. `per_country=0` brings back the old behaviour.

## Species complexes: `--include-complexes`

The count requests ask for `rank=species`: a taxon that iNaturalist observes mostly at « complex » rank (rank `complex`, for example meadow buttercup) is therefore not in them and is never suggested. `make propose ARGS="--group fleurs --include-complexes"` also queries `rank=complex` (one more request per count call) and keeps these taxa in the CSV, marked `complex` in the `rang taxonomique` column (`species` otherwise). A complex is not a deck species: the human chooses the member species to rank. Without the option, the behaviour is unchanged. The real behaviour of the API for these taxa could not be checked offline (no recorded fixture): check at the next real proposal.

## Bias corrected

The plain number of observations favours species that are heavily photographed in a few countries (very active local observer lists). Multiplying by the number of common countries puts a species that is widespread everywhere ahead of a species that is abundant but confined to a single country. The logarithm keeps a huge volume from crushing the spread.

## What the proposal does not decide

The CSV file is only an aid. The selection stays human and happens in `data/species/`: nothing is added or removed automatically. The `inat_id` column gives the iNaturalist identifier of the taxon (to copy into the entry's `inat_taxon`). The « id existant » (existing id) column flags the species already in the base.
