"""How the layers of national and world map products are called, as they arrive in a QGIS project.

Written by hand for this project from the public naming of each product: role -> geometry -> names. Codes such as
UN_VOL or VG250_GEM say nothing to a model that only reads words, yet they are what people really load.
"""
LAYERS = {
    'water': {
        'line': 'EL_IDR EL_VMS ASTA_F LN_CST gew01_l gew02_l gew03_l AX_Gewaesserachse AX_Wasserlauf DLM250_gew01_l TRONCON_HYDROGRAPHIQUE COURS_D_EAU LIMITE_TERRE_MER COURS_EAU_NATUREL '
                'hi_tramocurso_l hi_tramocurso_c BTN0302L_RIO BTN0305L_CAUCE BCN0302L_RIO EN_RIOS curso_de_agua_eixo SurfaceWater_Line WatercourseLink Watercourse_Link TidalBoundary SU_TidalBoundary NHDFlowline NHDArea_line '
                'gis_osm_waterways_free_1 gis_osm_waterways ne_10m_rivers_lake_centerlines ne_50m_rivers_lake_centerlines ne_10m_rivers_europe ne_10m_coastline ne_110m_coastline euhydro_river_net_l River_Net_l '
                'HydroRIVERS_v10 HydroRIVERS_v10_eu waterway_river waterway_stream waterway_canal natural_coastline overture_water swissTLM3D_TLM_FLIESSGEWAESSER TLM_FLIESSGEWAESSER watrcrsl water_l idrografia_l',
        'polygon': 'AB_CDA SP_ACQ INVASO A_BAGN AR_MAR gew01_f gew02_f gew03_f AX_StehendesGewaesser AX_Fliessgewaesser AX_Meer AX_Hafenbecken SURFACE_HYDROGRAPHIQUE PLAN_D_EAU SURFACE_EAU hi_laguna_s hi_embalse_s '
                   'BTN0308S_EMBALSE BTN0311S_LAGUNA BTN0302S_RIO SurfaceWater_Area TidalWater NHDWaterbody NHDArea tl_2023_06037_areawater tl_2022_areawater gis_osm_water_a_free_1 gis_osm_water_a ne_10m_lakes ne_50m_lakes '
                   'ne_110m_lakes ne_10m_ocean ne_50m_ocean ne_110m_ocean HydroLAKES_polys_v10 hybas_eu_lev06 hybas_eu_lev08 hybas_af_lev05 hybas_na_lev07 InlandWater WISE_WFD_SurfaceWaterBody ecrins_lak natural_water natural_bay '
                   'landuse_reservoir water_a water_polygons land_water TLM_STEHENDES_GEWAESSER'},
    'green': {
        'polygon': 'AR_VRD BOSCO FOR_PC CL_AGR_VERDE veg02_f veg03_f AX_Wald AX_Gehoelz AX_Heide ZONE_DE_VEGETATION FORET_PUBLIQUE PARC_OU_RESERVE formation_vegetale_bdforet BDFORET_V2 MFE50 MFE25 MFE_madrid IFN4 '
                   'BTN0402S_VEGETACION TQ_Woodland SU_Woodland Woodland OSOpenGreenspace_GB TQ_GreenspaceSite GreenspaceSite greenspace_site OpenGreenspace Natura2000_end2021 Natura2000_end2022 Natura2000_end2023 '
                   'WDPA_WDOECM WDPA_poly WDPA_Mar2024_Public_polygons CDDA_2023 SIC_ZSC_ZPS sic_zsc zps EUAP parchi_naz RAMSAR ZSC ZEC LIC ZEPA REDNATURA2000 znieff1 znieff2 leisure_park leisure_garden landuse_forest '
                   'landuse_grass landuse_meadow natural_wood natural_grassland natural_scrub TreeCover TCD_2018 forest_a forest_type',
        'point': 'ALBERO ALBERI PT_ALB natural_tree AX_Baum arbre_isole tree_point',
        'line': 'FILARI FILAR AL_FIL natural_tree_row HAIE haie_lineaire'},
    'built': {
        'polygon': 'UN_VOL EDIFC EDIFIC CS_EDI MN_EDI ELE_COP EDI_MIN CR_EDF ED_ACC AT_TERR_EDI FABBRICATI_CAT gebaeudeBauwerk gebaeude_bauwerk AX_Gebaeude AX_Bauteil hu_de HU_DE_shp hausumringe_by HU_NW sie02_f sie01_f sie04_f gebaeude_f '
                   'BATIMENT BATI_INDIFFERENCIE BATI_INDUSTRIEL BATI_REMARQUABLE CONSTRUCTION_SURFACIQUE CONSTRUCTION_LEGERE CIMETIERE_BATI cadastre-31555-batiments cadastre-75056-batiments batiments-75 '
                   'bdnb_batiment_groupe batiment_construction BTN0507S_EDIF BTN0501S_EDIFICIO CONSTRU A.ES.SDGC.BU.28900.building A.ES.SDGC.BU.08900.building A.ES.SDGC.BU.41900.buildingpart buildingpart '
                   'TQ_Building SU_Building NY_Building OpenMapLocal_Building TQ_ImportantBuilding ImportantBuilding tl_buildings gis_osm_buildings_a_free_1 gis_osm_buildings_a building_footprint building_footprints building_yes '
                   'building_residential building_house overture_building overture_building_part building_part GoogleOpenBuildings open_buildings_v3 ms_building_footprints microsoft_buildings GHS_OBAT EUBUCCO TLM_GEBAEUDE_FOOTPRINT '
                   'BuildingFootprints DBSM lod1 LoD2 building_a edif_a',
        'point': 'edif_pt BTN0507P_EDIF'},
    'roads': {
        'line': 'EL_STR EL_VIA TR_STR EL_CIC AR_STR_L ver01_l ver02_l ver06_l AX_Strassenachse AX_Fahrbahnachse AX_Fahrwegachse AX_Weg TRONCON_DE_ROUTE ROUTE_NUMEROTEE_OU_NOMMEE ITINERAIRE_AUTRE VOIE_NOMMEE ROUTE_PRIMAIRE ROUTE500 '
                'TRONCON_ROUTE rt_tramo_vial rt_viaurbana BTN0605L_CARRETERA BTN0601L_AUTOPISTA BTN0608L_CALLE BTN0623L_VIA_URB BCN0605L_CARRETERA rede_viaria TQ_Road SU_Road NY_Road TQ_RoadTunnel RoadLink MotorwayLink road_link '
                'oproad_gb_roadlink oproad_gb SU_RoadLink tl_2023_06037_roads tl_2022_us_primaryroads tl_2023_06_prisecroads gis_osm_roads_free_1 gis_osm_roads ne_10m_roads ne_10m_roads_north_america GRIP4_region4 '
                'overture_segment highway_primary highway_secondary highway_tertiary highway_residential highway_motorway highway_footway highway_cycleway highway_path highway_service highway_trunk osmnx_edges graph_edges '
                'road_segment street_centerline centerline TLM_STRASSE GIP_LINKNETZ linknetz GrafoStradale grafo_iter_net iternet_elementi_stradali acc_l',
        'polygon': 'AC_VEI AC_PED AC_CIC AR_STR AR_VMS ver01_f AX_Strassenverkehr AX_Platz PISTE_ROUTE road_a carreggiata',
        'point': 'GZ_STR RoadNode road_node MotorwayJunction TQ_MotorwayJunction osmnx_nodes rt_portalpk'},
    'rail': {
        'line': 'EL_FER TR_FER EL_TRV EL_MET EL_FUN ver03_l AX_Bahnstrecke AX_Gleisachse TRONCON_DE_VOIE_FERREE VOIE_FERREE_NOMMEE TRONCON_VOIE_FERREE LGV rt_tramofc_linea rt_tramofc BTN0626L_FFCC BTN0628L_FFCC_AVE '
                'TQ_RailwayTrack SU_RailwayTrack RailwayTrack RailwayTunnel tl_2023_us_rails tl_2022_us_rails gis_osm_railways_free_1 gis_osm_railways ne_10m_railroads railway_rail railway_tram railway_subway railway_light_rail '
                'TLM_EISENBAHN geo-streckennetz strecken_polyline formes-des-lignes-du-rfn rail_link',
        'polygon': 'SD_FER SD_TRV ver03_f AX_Bahnverkehr'},
    'poi': {
        'point': 'gis_osm_pois_free_1 gis_osm_pois gis_osm_pofw_free_1 gis_osm_pofw gis_osm_transport_free_1 gis_osm_transport RailwayStation TQ_RailwayStation ne_10m_airports ne_10m_ports overture_place overture_places gtfs_stops '
                 'stops amenity_school amenity_hospital amenity_restaurant amenity_pharmacy shop_supermarket tourism_hotel public_transport_stop highway_bus_stop EQUIPEMENT_DE_TRANSPORT BPE BPE_ensemble bpe23 finess '
                 'PAI_SANTE PAI_ENSEIGNEMENT PAI_CULTURE_LOISIRS foursquare_places rt_estacionffcc_p haltestellen_zhv sie03_p',
        'polygon': 'gis_osm_pois_a_free_1 gis_osm_transport_a_free_1 ZONE_D_ACTIVITE_OU_D_INTERET TQ_FunctionalSite SU_FunctionalSite FunctionalSite amenity_parking amenity_school_a landuse_cemetery CIMETIERE TERRAIN_DE_SPORT sie02_f_sport'},
    'boundary': {
        'polygon': 'COMUNE PROVIN REGION COMUNI LIM_COM Com01012024 Com01012024_WGS84 Com01012023_g_WGS84 Com2011_WGS84 Prov01012024_g_WGS84 ProvCM01012024_WGS84 ProvCM01012023_g Reg01012024_g Reg01012023_WGS84 RipGeo01012024_g '
                   'R01_21_WGS84 R03_21_WGS84 R12_11_WGS84 R12_21_WGS84 R16_21 SEZ2011 SEZ2021 sezioni_istat ACE LOC2021 VG250_GEM VG250_KRS VG250_LAN VG250_VWG VG250_RBZ VG250_STA VG25_GEM vg1000_gem geb01_f AX_KommunalesGebiet AX_Gemeinde '
                   'AX_Bundesland GEMEINDE GEMEINDEN PLZ plz-5stellig STATISTIK_AUSTRIA_GEM STATISTIK_AUSTRIA_POLBEZ COMMUNE COMMUNE_FRMETDROM DEPARTEMENT REGION_FR EPCI CANTON ARRONDISSEMENT ARRONDISSEMENT_MUNICIPAL '
                   'COMMUNE_ASSOCIEE_OU_DELEGUEE COLLECTIVITE_TERRITORIALE communes-20220101 contours-iris CONTOURS-IRIS IRIS_GE iris_2023 cadastre-31555-sections cadastre-31555-communes QP2024 a_com2022 recintos_municipales_inspire_peninbal_etrs89 '
                   'recintos_provinciales_inspire recintos_provinciales recintos_autonomicas_inspire SECC_CE_20230101 SECC_CE_20240101 SECC_CPV_E_20111101 seccionado barrios_madrid MUNICIPIO TERMINO_MUNICIPAL '
                   'CAOP2023 CAOP2024 CAOP2024_Cont_AAD Cont_AAD_CAOP2020 Cont_Freguesias Cont_Municipios Cont_Distritos BGRI2011 BGRI2021 BGRI2021_1106 BGRI11_CONT CONCELHO FREGUESIA '
                   'district_borough_unitary_region county_region unitary_electoral_division_region parish_region Wards_December_2023 WD_DEC_2023_UK_BFC LAD_MAY_2024_UK_BFC LAD23 LSOA_2011 LSOA_2021_EW_BFC MSOA_2021 OA_2021_EW_BGC CTYUA_DEC_2023 '
                   'tl_2023_us_county tl_2023_us_state tl_2023_06_tract tl_2022_36_bg tl_2023_us_zcta520 tl_2023_06_place cb_2022_us_state_500k cb_2022_us_county_5m NUTS_RG_01M_2021_3035 NUTS_RG_20M_2024_4326 CNTR_RG_10M_2020 '
                   'LAU_RG_01M_2021 URAU_RG_100K_2021 ne_10m_admin_0_countries ne_50m_admin_0_countries ne_110m_admin_0_countries ne_10m_admin_1_states_provinces gadm41_ITA_1 gadm41_ITA_2 gadm41_FRA_3 gadm41_DEU_2 gadm36_ESP_4 geoBoundaries-ITA-ADM2 '
                   'geoBoundariesCGAZ_ADM0 overture_division_area admin_level_8 admin_level_4 boundary_administrative ADM0 ADM1 ADM2 adm3 TLM_HOHEITSGEBIET swissBOUNDARIES3D',
        'line': 'LM_COM LM_PRV geb01_l VG250_LI NUTS_BN_01M_2021_3035 CNTR_BN_10M_2020 ne_10m_admin_0_boundary_lines_land ne_10m_admin_1_states_provinces_lines ll_autonomica ll_municipal AdministrativeBoundary TQ_AdministrativeBoundary'},
    'other': {
        'polygon': 'PS_INC CL_AGR UN_SUO gis_osm_landuse_a_free_1 gis_osm_natural_a_free_1 gis_osm_places_a_free_1 ne_10m_land ne_110m_land ne_10m_urban_areas planet_osm_polygon U2018_CLC2018_V2020_20u1 CLC2018 CLC2012_IV_liv CLC12 clc_2018 IT001L3_ROMA_UA2018 '
                   'FR001L1_PARIS_UA2018 DE001L1_BERLIN_UA2018 UA2018 OCS_GE OCCUPATION_SOL OSO_2021 COS2018 COS2018v3 COS2015 SIOSE SIOSE_AR SIGPAC SIGPAC_recintos RPG_2022 PARCELLES_GRAPHIQUES PARCELLE cadastre-31555-parcelles cadastre-75056-parcelles '
                   'A.ES.SDGC.CP.28900.cadastralparcel A.ES.SDGC.CP.08900.cadastralparcel cadastralzoning AX_Flurstueck flurstuecke_nw sie05_f INSPIRE_parcels particelle_cat SRUP_REN SRUP_RAN REN RAN PAI_frane Mosaicatura_ISPRA pai_idr LU_2018 '
                   'Carta_Natura DUSAF6 DUSAF7 UDS_2019 usosuolo2018 UCS2016 zonage_urba prescription_surf osm_landuse land_a hex_grid fishnet voronoi',
        'point': 'PT_QUO CV_PTQ TOPONI TP_STR sie05_p AX_PunktAlsFestpunkt gis_osm_places_free_1 gis_osm_natural_free_1 gis_osm_traffic_free_1 LIEU_DIT_NON_HABITE ZONE_D_HABITATION TOPONYMIE DETAIL_OROGRAPHIQUE PYLONE SpotHeight NamedPlace TQ_SpotHeight '
                 'planet_osm_point ne_10m_populated_places centroidi centroids random_points vertices BAN adresses-31 ADRESSE nodes_grid civici GNSS waypoints track_points',
        'line': 'CV_LIV CV_DIS MU_DIV MU_SOS LIGNE_ELECTRIQUE CONDUITE LIGNE_OROGRAPHIQUE CANALISATION ElectricityTransmissionLine TQ_ElectricityTransmissionLine planet_osm_line shapes gtfs_shapes contour contours_10m isoipse_25 curvas_nivel tracks profile_line gridlines graticules',
        'raster': 'srtm_38_04 SRTM_GL1 aster_gdem GHS_BUILT_S GHS_POP_E2020 copernicus_dem DTM_1m DTM_10 tinitaly hillshade ombreggiatura S2A_MSIL2A LC08_L1TP WorldClim esa_worldcover ortofoto_agea NDVI'},
}


def rows():
    """(name, geometry, role), each name once."""
    seen = set()
    for role, by_geometry in LAYERS.items():
        for geometry, names in by_geometry.items():
            for name in names.split():
                if name not in seen:
                    seen.add(name)
                    yield name, geometry, role


# one map object in the words of each language, alone: "COMMUNE", "Gemeinde", "municipio" as the name of a layer of areas
SINGULAR = {
    'boundary': 'comune provincia regione municipio quartiere circoscrizione sezione frazione commune departement region canton quartier gemeinde kreis landkreis bundesland bezirk ortsteil stadtteil stadtgebiet stadtgrenze municipality province county '
                'district borough ward parish country countries state states nation municipio provincia comarca barrio distrito concelho freguesia bairro distrito limite confine boundary border',
    'roads': 'strada via viale sentiero pista road street lane path track route rue chemin sentier strasse weg pfad calle carretera camino estrada rua caminho',
    'water': 'fiume lago torrente fosso canale river lake stream pond canal riviere lac etang ruisseau fluss see bach teich rio lago arroyo embalse laguna ribeira lagoa mare sea ocean mer meer mar',
    'green': 'parco bosco giardino prato aiuola park wood forest garden meadow parc foret jardin pre wald wiese garten parque bosque jardin prado floresta jardim',
    'built': 'edificio fabbricato casa building house batiment maison immeuble gebaeude haus edificio casa construccion predio',
    'rail': 'ferrovia binario tramvia railway tram tramway metro voie_ferree bahn gleis ferrocarril tranvia',
    'poi': 'scuola ospedale farmacia museo biblioteca fermata parcheggio school hospital pharmacy museum library parking ecole hopital pharmacie musee arret schule krankenhaus apotheke haltestelle escuela hospital farmacia parada escola paragem',
}

# the tables of those products: the fields speak when the name does not ("export_final", "layer 3")
FIELDS = {
    'water': 'waterway,name,osm_id,width|osm_id,code,fclass,width,name|CLASSID,NOME_CA,TIPO_CA|OBJEKTART,GWK,NAM,BRG,WDM|ID,NATURE,PERSISTANC,FOSSE,CODE_HYDRO,LARGEUR|cod_uni,tipo_curso,nombre,orden,regimen|HYRIV_ID,NEXT_DOWN,ORD_STRA,DIS_AV_CMS'
             '|Hylak_id,Lake_name,Vol_total,Depth_avg|HYBAS_ID,SUB_AREA,UP_AREA|GNIS_ID,GNIS_NAME,REACHCODE,FTYPE,FCODE|eu_cd,surfaceWat,cYear|bacino,asta,regime,ordine|natural,water,name|WB_CODE,WB_NAME,CATEGORY',
    'green': 'leisure,landuse,name,osm_id|osm_id,natural,wood,leaf_type|SITECODE,SITENAME,SITETYPE,MS|CODE_TFV,TFV,ESSENCE|WDPAID,NAME,DESIG,IUCN_CAT|specie,altezza,diametro,data_impianto|species,height,dbh,planted|baumart,pflanzjahr,kronendurchmesser,stammumfang'
             '|genre,espece,hauteur,circonference|especie,altura,perimetro|TIPO_VERDE,SUPERFICIE,GESTIONE|leisure,access,sport',
    'built': 'UN_VOL_AV,UN_VOL_POR,EDIFC_TY,EDIFC_USO|building,building_levels,height,osm_id|osm_id,code,fclass,name,type|GFK,FOLIE,OI,AKTUALITAE|NATURE,USAGE1,USAGE2,HAUTEUR,NB_LOGTS,NB_ETAGES|currentUse,numberOfDwellings,numberOfBuildingUnits,dateOfConstruction'
             '|altezza,piani,epoca,uso|gebaeudefunktion,anzahlgeschosse,baujahr|h_max,h_min,footprint_area|class,subtype,num_floors,roof_shape|foglio,particella,subalterno,piano',
    'roads': 'highway,name,oneway,maxspeed,lanes|osm_id,code,fclass,name,ref,oneway,maxspeed,layer,bridge,tunnel|u,v,key,length,highway|EL_STR_TY,EL_STR_CF,EL_STR_LAR|NATURE,IMPORTANCE,NB_VOIES,SENS,VIT_MOY_VL|id_tramo,id_vial,claseD,tipo_vialD,sentidoD'
             '|roadNumber,roadName,formOfWay,roadClass|STATEFP,COUNTYFP,LINEARID,FULLNAME,RTTYP,MTFCC|WDM,BEZ,NAM,FSZ,BRF|toponimo,classifica,gestore,larghezza|road_class,road_flags,road_surface',
    'rail': 'railway,name,gauge,electrified|osm_id,code,fclass,name,layer,bridge,tunnel,gauge|EL_FER_TY,EL_FER_SCA,EL_FER_ELE|NATURE,ELECTRIFIE,LARGEUR,NB_VOIES,USAGE|strecke_nr,richtung,kmspri,elektrifiz|anchoViaD,electrificD,tipoLineaD|railway,usage,service,voltage|linea,binari,scartamento,elettrificazione',
    'poi': 'osm_id,code,fclass,name,addr|amenity,name,opening_hours,phone|shop,name,brand|stop_id,stop_name,stop_lat,stop_lon|stop_id,stop_code,stop_name,wheelchair_boarding|denominazione,indirizzo,telefono,orario|CODICESCUOLA,DENOMINAZIONESCUOLA,INDIRIZZOSCUOLA'
           '|TYPEQU,DEPCOM,LAMBERT_X|name,adresse,telefon,oeffnungszeiten|nombre,direccion,telefono,horario|nome,morada,telefone|confidence,categories,websites,brand',
    'boundary': 'COD_RIP,COD_REG,COD_PROV,PRO_COM,PRO_COM_T,COMUNE|COD_REG,DEN_REG,SHAPE_AREA|COD_PROV,DEN_UTS,SIGLA|SEZ21_ID,COD_COM,SEZ|AGS,ARS,GEN,BEZ,NUTS|INSEE_COM,NOM,INSEE_DEP,INSEE_REG,POPULATION|CODE_IRIS,NOM_IRIS,TYP_IRIS|CUSEC,CUMUN,CSEC,NMUN'
                '|NATCODE,NAMEUNIT,CODNUT1,CODNUT2|DICO,Freguesia,Municipio,Distrito|DTMNFR,NUTSII|LSOA21CD,LSOA21NM|WD23CD,WD23NM,LAD23CD|STATEFP,COUNTYFP,GEOID,NAMELSAD,ALAND,AWATER|NUTS_ID,LEVL_CODE,CNTR_CODE,NUTS_NAME|GID_0,GID_1,NAME_1,TYPE_1,ENGTYPE_1'
                '|ADMIN,ISO_A3,POP_EST,CONTINENT|admin_level,boundary,name',
    'other': 'id|fid,cat,value|ELEV|elevazione,quota|field_1,field_2,field_3|left,top,right,bottom|DN|distance,origin_id,destination_id|CODE_18,OBJECTID,Area_Ha|date,time,value,station|foglio,numero,allegato|numero,contenance,section|year,total,percent|join_count,target_fid'
             '|sample_id,depth,ph|timestamp,speed,heading|zona,destinazione,indice_if|fraccion,uso_sigpac,recinto',
}
