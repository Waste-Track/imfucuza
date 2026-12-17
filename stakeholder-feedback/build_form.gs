/**
 * Builds the "Imfucuza stakeholder feedback" Google Form.
 *
 * How to run:
 *   1. Go to https://script.google.com and click "New project".
 *   2. Delete the sample code, paste this whole file, and click Save.
 *   3. Choose buildImfucuzaFeedbackForm in the function menu and click Run.
 *      Google asks for permission to create forms in your Drive: allow it.
 *   4. Open View > Logs (or Execution log). It prints the edit link and the
 *      link to share with testers. The form is also in your Google Drive.
 *
 * Replace TEAM_CONTACT below before you run it.
 */

var APP_URL = 'https://imfucuza.vercel.app';
var TEAM_CONTACT = '[team WhatsApp number or email]'; // <-- replace this

function buildImfucuzaFeedbackForm() {
  var form = FormApp.create('Imfucuza: try the app and tell us what to improve');
  form.setDescription(
    'Imfucuza is a waste pickup app being piloted in Madina, Accra.\n\n' +
    '• Households ask for a waste pickup and pay a flat fee. The money is held, and the ' +
    'tricycle (aboboyaa) rider is paid only after the household gives the rider a PIN at the door. ' +
    'If the pickup doesn\'t happen, the household gets its money back.\n' +
    '• Households can also hand over sorted plastic. It is weighed and photographed, and they earn ' +
    'points to spend on vouchers at partner shops, with a leaderboard for their area.\n' +
    '• Riders get nearby jobs, see what they will be paid, and can work from the app or a basic phone.\n\n' +
    'Try it here: ' + APP_URL + '\n\n' +
    'It is in test mode. No real money moves when you "pay", and a test rider is assigned ' +
    'automatically, so you can try the whole flow wherever you are.\n\n' +
    'This form takes about 7 minutes. We are students on the ICS 591 course and will use your ' +
    'answers to improve the app and report on it in our class presentation. Answers are anonymous ' +
    'unless you choose to leave contact details at the end.'
  );
  form.setProgressBar(true);
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setLimitOneResponsePerUser(false);
  form.setConfirmationMessage(
    'Thank you! Your feedback goes straight into how we improve Imfucuza.'
  );

  // ---------- Page 1: consent ----------
  var consent = form.addMultipleChoiceItem()
    .setTitle('Do you agree to take part?')
    .setHelpText(
      'We store only your answers here. We do not ask for your name, and we will not put ' +
      'anything that identifies you in our presentation. You can stop at any time by closing this page. ' +
      'If you made an account in the app, it holds your phone number and the home location you entered; ' +
      'we use that only to run the test, and you can ask us to delete it (' + TEAM_CONTACT + ').'
    )
    .setRequired(true);

  // Create the page breaks first, so the branching choices can point at them.
  var pAbout = form.addPageBreakItem().setTitle('About you');
  var role = form.addMultipleChoiceItem()
    .setTitle('How did you try Imfucuza?')
    .setRequired(true);
  form.addMultipleChoiceItem()
    .setTitle('Where do you live or work?')
    .setChoiceValues([
      'Madina',
      'Elsewhere in La Nkwantanang-Madina (e.g. Adenta, Oyarifa, Ashaley Botwe)',
      'Elsewhere in Accra',
      'Outside Accra',
    ])
    .showOtherOption(true)
    .setRequired(true);
  form.addMultipleChoiceItem()
    .setTitle('What did you use to open the app?')
    .setChoiceValues(['Android phone', 'iPhone', 'Laptop or desktop computer', 'Tablet'])
    .showOtherOption(true)
    .setRequired(true);

  var pHouse = form.addPageBreakItem()
    .setTitle('Household questions')
    .setHelpText('Answer these about the household side of the app: asking for a pickup, paying, and plastic for points.');
  buildHouseholdSection(form);
  var alsoRider = form.addMultipleChoiceItem()
    .setTitle('Did you also try the app as a rider?')
    .setRequired(true);

  var pRider = form.addPageBreakItem()
    .setTitle('Rider questions')
    .setHelpText(
      'Answer these about the rider side: getting jobs, finding the house, collecting the PIN, ' +
      'weighing plastic and getting paid.\n\n' +
      'To try it, sign up in the app and choose to become a rider. A supervisor has to approve you ' +
      'before you get jobs, so message us on ' + TEAM_CONTACT + ' after you apply.'
    );
  buildRiderSection(form);

  var pOther = form.addPageBreakItem()
    .setTitle('Other stakeholders')
    .setHelpText('For recyclers, shop owners, waste companies, assembly officials, researchers, and anyone else affected by household waste in Madina.');
  buildOtherSection(form);

  var pClose = form.addPageBreakItem().setTitle('Last few questions');
  buildClosingSection(form);

  // ---------- Branching ----------
  consent.setChoices([
    consent.createChoice('Yes, I agree', FormApp.PageNavigationType.CONTINUE),
    consent.createChoice('No', FormApp.PageNavigationType.SUBMIT),
  ]);
  role.setChoices([
    role.createChoice('As a household: I asked for a pickup or tried plastic for points', pHouse),
    role.createChoice('As a rider', pRider),
    role.createChoice('Both household and rider', pHouse),
    role.createChoice('I didn\'t use it, but it would affect me or my work (e.g. recycler, shop, waste company, assembly official)', pOther),
  ]);
  alsoRider.setChoices([
    alsoRider.createChoice('Yes', pRider),
    alsoRider.createChoice('No', pClose),
  ]);
  // After the rider page, skip the "other stakeholders" page.
  pOther.setGoToPage(pClose);

  Logger.log('Edit the form:   ' + form.getEditUrl());
  Logger.log('Send to testers: ' + form.getPublishedUrl());
}

function buildHouseholdSection(form) {
  form.addMultipleChoiceItem()
    .setTitle('How does your household get rid of its waste today?')
    .setChoiceValues([
      'An aboboyaa (tricycle) rider collects it',
      'A waste company collects it (e.g. Zoomlion, Jekora Ventures)',
      'We take it to a communal container or dump site',
      'We burn or bury it',
    ])
    .showOtherOption(true)
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('What is your biggest problem with how waste is collected now?')
    .setChoiceValues([
      'Collectors don\'t come, or come late',
      'I can\'t reach a collector when I need one',
      'The price changes or feels unfair',
      'Waste is dumped badly after collection',
      'No real problem',
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('Which of these did you try? (tick all)')
    .setChoiceValues([
      'Signing in with my phone number',
      'Asking for a waste pickup',
      'Paying the pickup fee (test payment)',
      'Watching the rider on the map',
      'Giving the rider my PIN to confirm the pickup',
      'Asking for a plastic collection',
      'Seeing my points',
      'Looking at the leaderboard',
      'Looking at or redeeming a voucher',
      'Making a complaint',
    ])
    .showOtherOption(true)
    .setRequired(true);

  form.addScaleItem()
    .setTitle('How easy was it to ask for a pickup?')
    .setBounds(1, 5).setLabels('Very hard', 'Very easy')
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('Was it clear how much the pickup would cost before you paid?')
    .setChoiceValues(['Yes', 'Somewhat', 'No'])
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('What would you be willing to pay for one pickup of household waste?')
    .setChoiceValues(['Less than GH₵10', 'GH₵10–20', 'GH₵21–30', 'GH₵31–50', 'More than GH₵50'])
    .setRequired(false);

  var trustGrid = form.addGridItem()
    .setTitle('How much do you agree with these?')
    .setRows([
      'I would trust the app with my money because the rider is only paid after I give the PIN',
      'Seeing the rider on the map and the arrival time was useful',
      'The messages in the app were easy to understand',
      'I would sort my plastic to earn points',
      'I am comfortable giving the app my phone number and home location',
    ])
    .setColumns(['Strongly disagree', 'Disagree', 'Not sure', 'Agree', 'Strongly agree'])
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('Which rewards would make you sort plastic? (tick up to 3)')
    .setChoiceValues([
      'Airtime or mobile data',
      'Mobile money (cash)',
      'Shopping vouchers (e.g. groceries at a local shop)',
      'A discount on my waste pickup fee',
      'Winning on the area leaderboard',
      'I wouldn\'t sort plastic for rewards',
    ])
    .showOtherOption(true)
    .setValidation(FormApp.createCheckboxValidation().requireSelectAtMost(3).build())
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('The app checks plastic photos automatically. When it isn\'t sure, a person checks the photo and your points can take longer. How do you feel about that?')
    .setChoiceValues([
      'Fine, I\'d rather it be checked properly',
      'Fine if I\'m told how long it will take',
      'I\'d be annoyed by any delay',
      'Not sure',
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('Did anything go wrong, stop working, or confuse you? What happened, and what did the app show you?')
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('If you could change one thing for households, what would it be?')
    .setRequired(false);
}

function buildRiderSection(form) {
  form.addMultipleChoiceItem()
    .setTitle('Do you ride an aboboyaa (tricycle) to collect waste?')
    .setChoiceValues([
      'Yes, I do it now',
      'I used to',
      'No, I tested the rider side to give feedback',
    ])
    .setRequired(true);

  form.addMultipleChoiceItem()
    .setTitle('What kind of phone do you (or the riders you know) mostly use?')
    .setChoiceValues(['Smartphone', 'Basic phone (no internet apps)', 'Both'])
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('How do riders find waste jobs today? (tick all)')
    .setChoiceValues([
      'Riding round the streets and calling out',
      'Regular customers call or WhatsApp them',
      'Through an assembly or company contract',
      'Word of mouth',
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('Which of these did you try? (tick all)')
    .setChoiceValues([
      'Applying to be a rider',
      'Going on duty',
      'Getting a job offer',
      'Using the map to find the house',
      'Entering the household\'s PIN',
      'Weighing and photographing plastic',
      'Looking at my earnings',
      'Asking for a payout',
    ])
    .showOtherOption(true)
    .setRequired(true);

  form.addScaleItem()
    .setTitle('How easy was it to get and complete a job?')
    .setBounds(1, 5).setLabels('Very hard', 'Very easy')
    .setRequired(false);

  form.addGridItem()
    .setTitle('How much do you agree with these?')
    .setRows([
      'The address and landmark were enough to find the house',
      'Asking the household for a PIN at the door is practical',
      'I could see clearly how much I would be paid for each job',
      'The pay per job is fair',
      'The app would not use too much of my data or battery',
      'I could do everything I need from a basic phone (USSD)',
    ])
    .setColumns(['Strongly disagree', 'Disagree', 'Not sure', 'Agree', 'Strongly agree'])
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('What should happen if the household isn\'t home or can\'t find the PIN?')
    .setChoiceValues([
      'Let me call or text the household from the app',
      'Let me take a photo of the waste as proof',
      'A supervisor should decide',
      'I should still be paid for the trip',
    ])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('When the app isn\'t sure a photo shows plastic, a supervisor decides and your pay for it can take longer. Is that fair?')
    .setChoiceValues(['Yes', 'Yes, if it\'s decided the same day', 'No', 'Not sure'])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('How often would you want to be paid?')
    .setChoiceValues(['After every job', 'Every day', 'Every week'])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('Do you have a scale to weigh plastic?')
    .setChoiceValues(['Yes', 'No, but I could get one', 'No, and it would be hard to get one'])
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('Did anything go wrong, stop working, or confuse you? What happened, and what did the app show you?')
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('What would stop riders you know from using Imfucuza?')
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('If you could change one thing for riders, what would it be?')
    .setRequired(false);
}

function buildOtherSection(form) {
  form.addMultipleChoiceItem()
    .setTitle('Which best describes you?')
    .setChoiceValues([
      'Plastic recycler or aggregator',
      'Shop owner (possible voucher partner)',
      'Waste collection company',
      'Municipal assembly or government official',
      'Researcher or NGO',
      'Resident who doesn\'t want to use the app',
    ])
    .showOtherOption(true)
    .setRequired(true);

  form.addParagraphTextItem()
    .setTitle('What would you need from Imfucuza for it to be useful to you (or your organisation)?')
    .setRequired(false);

  form.addParagraphTextItem()
    .setTitle('What could go wrong for you, or for people around you, if Imfucuza fails or is misused?')
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('Would you be open to working with Imfucuza in a pilot?')
    .setChoiceValues(['Yes', 'Maybe, I\'d need to know more', 'No'])
    .setRequired(false);
}

function buildClosingSection(form) {
  form.addScaleItem()
    .setTitle('How likely are you to recommend Imfucuza to a friend or neighbour?')
    .setBounds(0, 10).setLabels('Not at all likely', 'Extremely likely')
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('Should households and riders in Madina start using Imfucuza for real?')
    .setChoiceValues([
      'Yes, it\'s ready now',
      'Yes, in a small trial with support from the team',
      'Not yet, it needs changes first',
      'No',
    ])
    .setRequired(true);

  form.addParagraphTextItem()
    .setTitle('What must be fixed or added before you would use it (or recommend it)?')
    .setRequired(false);

  form.addCheckboxItem()
    .setTitle('Which language would you prefer the app in? (tick all)')
    .setChoiceValues(['English', 'Twi', 'Ga', 'Ewe', 'Hausa', 'Dagbani'])
    .showOtherOption(true)
    .setRequired(false);

  form.addMultipleChoiceItem()
    .setTitle('May we contact you for a short follow-up chat?')
    .setChoiceValues(['Yes', 'No'])
    .setRequired(false);

  form.addTextItem()
    .setTitle('If yes: a phone number or email we can reach you on (optional)')
    .setHelpText('We use this only to contact you about this feedback, keep it off our presentation, and delete it when the course ends.')
    .setRequired(false);
}
