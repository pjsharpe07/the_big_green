SELECT
    player_id AS asa_player_id
    , season_name
    , player_name
    , nationality
    , primary_general_position
    , secondary_general_position
    , primary_broad_position
    , secondary_broad_position
    , CAST(birth_date AS DATE) AS birth_date
    , height_ft
    , height_in
    , competition
--	, "_loaded_at" 
FROM {{ source('asa', 'players') }}
WHERE competition = '{{ var("competition") }}'
