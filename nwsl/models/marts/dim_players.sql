select 
      asa_player_id
    , seasons
    , player_name
    , nationality
    , primary_general_position
    , secondary_general_position
    , primary_broad_position
    , secondary_broad_position
    , birth_date
    , height_ft
    , height_in
    , height_total_in
    , competition
from {{ ref('int_players') }}
