import unittest

from app.salto.models import SaltoSearchFilters
from app.salto.parser import parse_training_detail, parse_training_list


BROWSE_HTML = """
<html><body>
  <h1>We found 87 training offers matching your search!</h1>
  <form action="/tools/european-training-calendar/browse/" method="get">
    <input type="hidden" name="b_offset" value="0"/>
    <input type="hidden" name="b_limit" value="10"/>
    <input type="hidden" name="b_order" value="applicationDeadline"/>
  </form>
  <li class="result-container clearfix">
    <div class="tool-item tool-item-compact tool-item-wide training training-compact tile shadow">
      <p class="tool-item-category-container mrgn-btm-11">
        <span class="h3 tool-item-category">Training Course</span>
      </p>
      <div class="tool-item-description">
        <h2 class="tool-item-name">
          <a href="https://www.salto-youth.net/tools/european-training-calendar/training/how-to-communicate-digital-related-threats.14515/" class="link fakelink">
            How to Communicate Digital Related Threats
          </a>
        </h2>
        <p class="h5">24-29 August 2026</p>
        <p class="microcopy mrgn-btm-17">Korbielow, Poland</p>
        <p class="mrgn-btm-22 h5">A course using gamification and escape rooms to help young people understand digital safety.</p>
        <div class="callout-module clearfix mrgn-btm-22">
          <p>Application deadline <span class="microcopy microcopy-light">(24h UTC)</span>:</p>
          <p class="h3 mrgn-btm-2"> 7 June 2026</p>
        </div>
      </div>
      <div class="tool-item-short-overview mrgn-btm-22">
        <p class="microcopy microcopy-light mrgn-btm-3">This activity is for participants from</p>
        <p class="tightened-bodycopy">
          Erasmus+ Youth Programme countries
          <img class="info-tooltip-icon" title="Austria, Spain, Italy, Portugal, Ireland"/>,
          Western Balkan countries
          <img class="info-tooltip-icon" title="Albania, Montenegro"/>
        </p>
      </div>
    </div>
  </li>
  <ol class="pagination clearfix">
    <li><a class="entry pagenr" href="./?b_offset=10&amp;b_limit=10&amp;b_order=applicationDeadline">2</a></li>
    <li><a class="entry link next-page" href="./?b_offset=10&amp;b_limit=10&amp;b_order=applicationDeadline">Next page</a></li>
  </ol>
</body></html>
"""


DETAIL_HTML = """
<html><body>
  <h1>How to Communicate Digital Related Threats</h1>
  <p>Training Course</p>
  <p>24-29 August 2026 | Korbielow, Poland</p>
  <p>This course helps youth workers communicate digital safety with non-formal methods.</p>
  <p>Objectives:</p>
  <ul>
    <li>Explore gamified learning and escape rooms.</li>
    <li>Build practical tools for young people.</li>
  </ul>
  <p>For whom:</p>
  <ul>
    <li>Youth workers, educators and trainers.</li>
    <li>Participants have to be at least 18 years old and able to work in English.</li>
  </ul>
  <a href="https://www.salto-youth.net/tools/european-training-calendar/application-procedure/16128/">Apply now!</a>
  <p>Application deadline <span>(24h UTC)</span> : 7 June 2026</p>
  <p>Date of selection: 25 June 2026</p>
  <h3>Training overview</h3>
  <p>http://trainings.salto-youth.net/14515</p>
  <p>This Training Course is</p>
  <p>for</p>
  <p>22 participants</p>
  <p>from</p>
  <p>Erasmus+ Youth Programme countries <img title="Austria, Spain, Italy, Portugal, Ireland"/></p>
  <p>and recommended for</p>
  <p>Youth workers, Trainers</p>
  <p>Working language(s):</p>
  <p>English</p>
  <p>Organiser:</p>
  <p>SALTO EECA (SALTO Resource Centre)</p>
  <p>Co-organiser(s):</p>
  <ul><li>Polish NA (National Agency)</li></ul>
  <p>Contact for questions:</p>
  <p>Anna Hryshkevich</p>
  <p>E-Mail:</p>
  <p>anna@example.org</p>
  <h3>Costs</h3>
  <h4>Participation fee</h4>
  <p>No participation fee for selected participants.</p>
  <h4>Accommodation and food</h4>
  <p>Accommodation and food are covered.</p>
  <h4>Travel reimbursement</h4>
  <p>Travel costs will be reimbursed by National Agencies.</p>
</body></html>
"""


class SaltoParserTests(unittest.TestCase):
    def test_build_search_filters_encode_salto_query_parameters(self):
        filters = SaltoSearchFilters(
            keyword="digital safety",
            participating_country="country-27",
            activity_type="4",
            order="applicationDeadline",
            deadline_after="2026-06-07",
        )

        query = filters.to_query(offset=10, limit=25)

        self.assertEqual(query["b_offset"], "10")
        self.assertEqual(query["b_limit"], "25")
        self.assertEqual(query["b_keyword"], "digital safety")
        self.assertEqual(query["b_participating_countries"], "country-27")
        self.assertEqual(query["b_activity_type"], "4")
        self.assertEqual(query["b_application_deadline_after_day"], "7")
        self.assertEqual(query["b_application_deadline_after_month"], "6")
        self.assertEqual(query["b_application_deadline_after_year"], "2026")

    def test_parse_training_list_extracts_cards_pagination_and_eligibility(self):
        page = parse_training_list(BROWSE_HTML)

        self.assertEqual(page.total, 87)
        self.assertEqual(page.next_offset, 10)
        self.assertEqual(len(page.offers), 1)
        offer = page.offers[0]
        self.assertEqual(offer.external_id, "14515")
        self.assertEqual(offer.title, "How to Communicate Digital Related Threats")
        self.assertEqual(offer.activity_type, "Training Course")
        self.assertEqual(offer.activity_start_date, "2026-08-24")
        self.assertEqual(offer.activity_end_date, "2026-08-29")
        self.assertEqual(offer.activity_city, "Korbielow")
        self.assertEqual(offer.activity_country, "Poland")
        self.assertEqual(offer.application_deadline_date, "2026-06-07")
        self.assertIn("gamification", offer.summary)
        self.assertIn("Erasmus+ Youth Programme countries", offer.eligible_participant_groups)
        self.assertIn("Spain", offer.eligible_countries)
        self.assertIn("Montenegro", offer.eligible_countries)

    def test_parse_training_detail_enriches_offer_fields(self):
        detail = parse_training_detail(DETAIL_HTML, url="https://www.salto-youth.net/tools/european-training-calendar/training/how-to-communicate-digital-related-threats.14515/")

        self.assertEqual(detail.external_id, "14515")
        self.assertEqual(detail.application_url, "https://www.salto-youth.net/tools/european-training-calendar/application-procedure/16128/")
        self.assertEqual(detail.selection_date, "2026-06-25")
        self.assertEqual(detail.participant_count, 22)
        self.assertEqual(detail.working_languages, ["English"])
        self.assertEqual(detail.organiser, "SALTO EECA (SALTO Resource Centre)")
        self.assertEqual(detail.coorganisers, ["Polish NA (National Agency)"])
        self.assertEqual(detail.contact_name, "Anna Hryshkevich")
        self.assertEqual(detail.contact_email, "anna@example.org")
        self.assertIn("Youth workers", detail.recommended_for)
        self.assertIn("at least 18", detail.for_whom)
        self.assertIn("Accommodation and food are covered", detail.costs)
        self.assertIn("No participation fee", detail.participation_fee)
        self.assertIn("Accommodation and food are covered", detail.accommodation_and_food)
        self.assertIn("Travel costs will be reimbursed", detail.travel_reimbursement)
        self.assertIn("gamified learning", detail.description)


if __name__ == "__main__":
    unittest.main()
