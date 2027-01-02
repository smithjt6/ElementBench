'''
Local NIST atomic spectroscopy SQLite databases (Handbook and ASD).

    build      downloads and parses the NIST Handbook into `nist_handbook.sqlite` (Tier 3)
    query      read-only Handbook lookups used by the analysis code
    asd_build  downloads and parses NIST ASD TSV tables into `nist_asd.sqlite` (Tier 3)
    asd_query  read-only ASD lookups (cm^-1 -> eV on query)
'''
