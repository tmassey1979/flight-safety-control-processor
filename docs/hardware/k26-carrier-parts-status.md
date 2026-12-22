# K26 carrier: part status and stock

Checked 2026-12-21 from distributor and maker pages, some of them cached copies (dates given where they are old). Recheck before ordering.
"Active" is the seller's or maker's product status. "Low risk" is TrustedParts' lifecycle rating, not a maker's statement.
Neither means the part is rated for carrying people.

## Replaced in the schematic

| Was | Now | Why, and stock of the new part |
|---|---|---|
| ADM6-60-01.5-L-4-2-A (both K26 connectors) | ADM6-60-01.5-L-4-0-A-TR | Old part **obsolete** at DigiKey, which lists the new one as the maker's substitute. Arrow EMEA 835, Mouser 106, Newark 4, DigiKey 0, 8 week lead time at Sager. Two per board. **Not yet confirmed:** land pattern, and mating with the K26 |
| PCA9615DP | TCA9617ADGKR | Old part **obsolete**. Active, DigiKey 25,094. No longer differential, so the compass cable must be short |
| DPS368XTSA1 | MS561101BA03-50 | Old part 0 at DigiKey and Mouser, 52 week lead time. New part active, Mouser 27,312 on one page and 18 on another, Newark 3,000+, TTI 7,200. Needs a different driver |
| TLV75801PDBVR | TLV75719PDBVR | Old part 0 at DigiKey. Active, DigiKey 2,192 |
| XT30U-M | XT30UPB-M | Old number is a cable plug. LCSC 60,985 |
| WSL25125L000FEA (5 mohm) | WSLP25125L000FEA | Old part due June 2027. DigiKey 1,664 |
| 0.47 uH inductors, no part number | XGL5020-471MEC | In stock at Coilcraft |
| 4 mohm shunt, no part number | KRL2012E-M-R004-F-T5 | Active, DigiKey 54,205 |
| 20 mohm shunts, no part number | PRL1632-R020-F-T1 | Active, DigiKey 21,846 |

## Risk: buy early or plan a substitute

No better-stocked part that fits was found for the first four rows.

| Part | Finding | Suggestion |
|---|---|---|
| ICM-45686 (IMU A) | 0 at DigiKey, Mouser, Avnet and Newark, 45 week lead time. LCSC 3,715 | Buy early. Murata SCH16T-K01 is active and a higher grade, but costs about $66 and had 0 at DigiKey |
| BMI088 (IMU B) | 0 at DigiKey and Mouser, 5,000 due February 2027. LCSC 1,179 | Buy early. BMI270 has stock but is a lower grade |
| PMW3901MB-TXQT (optical flow) | No status or authorized stock found. LCSC 133 to 204 | Not a production part today. PAA3905E1-Q is sold by quote only through EPS Global. The aircraft must fly without it |
| TPS2553DBVR | Low risk. DigiKey and Mouser 0, Spirit 5,148, 26 week lead time | Buy early |
| TMP117AIDRVR | Low risk. DigiKey and Mouser 0, Spirit 55, 26 week lead time | Housekeeping only, replace if still short |
| TPS259531DSGR | Low risk. Mouser 227, Spirit 330, DigiKey 13 | Buy early |
| TCAN1044AVDRQ1 | DigiKey 0, 2,500 due January 2027. LCSC 778 | TCAN1044AVDRBRQ1 (smaller package) DigiKey 638 |
| DP83867CRRGZR | Low risk. Spirit 2,591, Mouser 36, DigiKey 1 | Buy early |
| TPS7A2033PDBVR | DigiKey and Mouser 0, 1,730 due January 2027. LCSC 51,530 | Buy early |
| CGA6M3X7S2A475K200AB | DigiKey 0, 1,000 due January 2027 | Many makers offer 4.7 uF 100 V |
| TPS26630RGER | Active, DigiKey 0 until March 2027, LCSC 2,184 | Used on the 6S small vehicle. Buy early. The larger vehicle needs a different input |
| INA228AIDGSR | LCSC 1,745. Rated to 85 V | Fine for the 6S small vehicle. Not usable directly on a pack above 85 V |

## In stock

| Part | Finding |
|---|---|
| NVT4858HKZ | DigiKey 87,842 |
| INA226AIDGSR | Active, DigiKey 73,687 |
| MMC5983MA | Mouser 56,696, DigiKey 29,319 |
| PCA9306DCUR | Low risk. DigiKey 199,000, Spirit 50,059, Arrow 6,805, Mouser 4,107 |
| SN74LVC1T45DBVR | Active. Spirit 194,801, DigiKey 38,900, Arrow 27,000 |
| SM06B-GHS-TB | Active. Future 25,000, Mouser 6,906, TLC 5,959 |
| TPS628503QDRLRQ1 | Low risk. Spirit 39,461, DigiKey 11,315, Mouser 114 |
| TPS7A2018PDBVR | DigiKey 18,228 |
| LM5148RGYR | Low risk. DigiKey 13,338, Spirit 2,664, Mouser 855 (November copy) |
| TLV75710PDBVR | Active. Mouser 13,578, Spirit 10,377, DigiKey 4,194, Arrow 2,196 |
| DM3AT-SF-PEJM5 | DigiKey 16,235 |
| SMA 132289 | Mouser 10,401, DigiKey 9,844 |
| BMP384 | LCSC 9,100, Mouser 4,980, DigiKey 70 |
| TLV75725PDBVR | Mouser 5,841 |
| ZED-F9P-04B | Active, DigiKey 5,567 |
| S06B-XASK-1 | Active. Future 2,000, Newark 1,920, TME 939, Mouser 367 |
| ASM330LHHXTR | DigiKey 4,518 (October copy). ST lists it as available until January 2038 |
| JK0654219NL | Active, DigiKey 808 |
| XGL6060-222MEC | In stock at Coilcraft |

### Added for the interfaces and the larger vehicle (2026-12-21)

| Part | Finding |
|---|---|
| ISO1452DWR | Low risk. Spirit 5,413, DigiKey 2,240, Mouser 1,379 |
| ISO1044BDR | Low risk. Mouser 14,397, Spirit 5,105, DigiKey 4,534 (October copy) |
| UCC12050DVER | Low risk. Spirit 939, DigiKey and Mouser 0, 26 week lead time. Three per small vehicle, buy early |
| LM74800QDRRRQ1 | Low risk. DigiKey 25,061, Spirit 23,429 |
| LM74700QDBVRQ1 | Low risk. Spirit 4,346, Mouser 1,309, DigiKey 0 |
| Molex 43045-0800 (same family as the connectors used) | Avnet 93,735, Newark 16,027, Mouser 12,514. The 4 and 6 pin sizes were not checked |
| TEP 75-7212WI | Active. Sager 45, TRC 45 (possibly the same stock), DigiKey 7. TEP 75-4812WI not checked |

### Added for the motor gate, radio kill and power board (2026-12-22)

| Part | Finding |
|---|---|
| SN74CB3Q3245PWR | Active. DigiKey 3,813. Chosen because SN74CBTLV3245APWR was out of stock |
| SN74LVC1G123DCUR | DigiKey 7,155 in the DCT package. The DCU package used here was not read |
| TPS48111LQDGXRQ1 | Active. Mouser 4,433, Arrow 0, 26 week lead time |
| IPT010N08NM5ATMA1 | Active. DigiKey 1,276. Chosen because IAUT300N08S5N012 had 25 at Mouser |
| SMCJ26CA-13-F | Active. Listed at DigiKey, Mouser, LCSC and TME, stock count not read |
| WSLP5931L2000FEA | Active. DigiKey 2,646 |
| LM5164DDAT | DigiKey 3,296 (October copy). LMR36520 and the LM5164DDAR reel version were out of stock |
| LTC6993 timers | Rejected: active, but no stock at DigiKey |

Stock not read: SN74HC14, HC20, HC21, HC74 and HC164 in TSSOP-14, SN74LVC1G02, 1G08, 1G10, 1G14 and 1G17, ADS1115IDGSR, B260A, B560C, BAT54,
1206L050YR, SM08B-SRSS-TB, SM03B-GHS-TB, 43650-0400, XT30UPB-F, MSS1246T-473MLB and the 1% C0G timing capacitors.

Listed as active, stock count not read: CSD18563Q5A (26 week lead time), CGA6P1X7S1A476M250AC, SMCJ33CA-13-F, TPD1E05U06DPYR,
ESD2CAN24DBZRQ1, ECS-2520MV-250-CN-TR.

## Not confirmed

- CSD19537Q3, SMBJ6.0A, PESD5V0S1BB, BSS138 and MMBT3904: status not read. The last four are made by several makers.
- Fuse F1, capacitor C6 and the general resistors and capacitors have no part number yet, so they cannot be checked. Choose them at layout.
