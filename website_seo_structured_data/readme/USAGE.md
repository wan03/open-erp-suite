In Website › Configuration › Settings, choose the website at the top, then fill in
the section "Business details for search engines" (website designers):

1. **Business type**. One of these schema.org types:

   | Type                        | Kind                     |
   | --------------------------- | ------------------------ |
   | Organization (default)      | not a local business     |
   | OnlineStore                 | not a local business     |
   | LocalBusiness               | local business           |
   | Store                       | local business           |
   | Restaurant                  | local business           |
   | ProfessionalService         | local business           |
   | HomeAndConstructionBusiness | local business           |
   | AutoRepair                  | local business           |
   | BeautySalon                 | local business           |
   | MedicalClinic               | local business           |
   | Dentist                     | local business           |
   | LegalService                | local business           |
   | RealEstateAgent             | local business           |
   | TravelAgency                | local business           |
   | LodgingBusiness             | local business           |

2. For a local business: **Opening hours** (one line per day and time slot; a day can
   have several lines, and closing must be after opening) and **Price range** (up to 30
   characters, for example `RD$$`). The map coordinates are those of the company's
   contact (Geo Latitude and Geo Longitude); both must be set.
3. **Returns**: not stated, accepted within a number of days (1 to 365, with who pays
   return shipping), no returns, or accepted at any time.

Name, address, phone, email and tax ID are edited on the company; the logo and social
links in the website settings and editor.

To check the result, test the home page's URL with Google's Rich Results Test, or look
for `<script type="application/ld+json">` in the head of the home page's source. The
blocks are only on the home page.
