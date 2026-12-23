SELECT
    team_id AS asa_team_id
    , team_name
    , team_short_name
    , team_abbreviation
FROM {{ source('asa', 'teams') }}
WHERE competition = '{{ var("competition") }}'
