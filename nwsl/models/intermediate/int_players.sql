SELECT
    asa_player_id
    , season_name
    , player_name
    , nationality
    , primary_general_position
    , secondary_general_position
    , primary_broad_position
    , secondary_broad_position
    , birth_date
    , height_ft
    , height_in
    , height_ft * 12 + height_in AS height_total_in
    , competition
    , CASE JSON_TYPE(season_name::JSON)
        -- ["2023","2024"] -> [2023, 2024]
        WHEN 'ARRAY' THEN FROM_JSON(season_name::JSON, '["INTEGER"]')
        WHEN 'VARCHAR' THEN [(season_name::JSON ->> '$')::INTEGER]      -- "2024"          -> [2024]
        -- {}              -> []
        ELSE []::INTEGER[]
    END AS seasons
FROM {{ ref('stg_asa_players') }}
