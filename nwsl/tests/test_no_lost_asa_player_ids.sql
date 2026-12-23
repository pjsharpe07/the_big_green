SELECT
    stg.asa_player_id AS stg_asa_player_id
    , inter.asa_player_id AS int_asa_player_id
    , mart.asa_player_id AS mart_asa_player_id
FROM {{ ref('stg_asa_players') }} AS stg
FULL OUTER JOIN {{ ref('int_players') }} AS inter
    ON stg.asa_player_id = inter.asa_player_id
FULL OUTER JOIN {{ ref('dim_players') }} AS mart
    ON stg.asa_player_id = mart.asa_player_id
WHERE
    inter.asa_player_id IS NULL
    OR mart.asa_player_id IS NULL
