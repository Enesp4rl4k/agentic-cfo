import { brand } from "@/lib/branding";

export type MessageTree = {
  product: {
    name: string;
    tagline: string;
  };
  nav: {
    general: string;
    finance: string;
    analysis: string;
    csuite: string;
    portal: string;
    commandCenter: string;
    dashboard: string;
    upload: string;
    billing: string;
    integrations: string;
    smmm: string;
    smmmOnay: string;
  };
  provenance: {
    real: string;
    realHint: string;
    estimated: string;
    estimatedHint: string;
    benchmark: string;
    benchmarkHint: string;
  };
  ledger: {
    title: string;
    body: string;
    period: string;
    rows: string;
    revenue: string;
    expense: string;
    duplicatesTitle: string;
    alreadyThere: string;
    lastUpload: string;
    openItems: string;
    settlementsTitle: string;
    settlesInvoice: string;
    settleYes: string;
    settleNo: string;
    keep: string;
    exclude: string;
    actionError: string;
    periodGroup: string;
    periodShown: string;
    presetThisMonth: string;
    presetLastMonth: string;
    presetThisQuarter: string;
    presetThisYear: string;
    presetLast12: string;
    presetCustom: string;
    customStart: string;
    customEnd: string;
    periodLoading: string;
    periodError: string;
    periodRetry: string;
    periodInvalidTitle: string;
    periodInvalidBody: string;
    periodDraftBody: string;
    periodEmpty: string;
    periodOfFigure: string;
    openItemsNote: string;
    futureOut: string;
    futureIn: string;
    futurePartial: string;
    futureShow: string;
    periodIncomplete: string;
    monthFormatHint: string;
    monthPlaceholder: string;
  };
  ledgerUpdate: {
    updating: string;
    updatingBody: string;
    stalled: string;
    stalledBody: string;
    emptyUpload: string;
  };
  cashRadar: {
    title: string;
    subtitle: string;
    startingCash: string;
    asOf: string;
    unknownCash: string;
    unknownCashBody: string;
    noGap: string;
    noGapScoped: string;
    noGapPartial: string;
    noGapPartialScoped: string;
    noGapHistory: string;
    noGapHistoryScoped: string;
    gapTitle: string;
    gapWeek: string;
    gapLowest: string;
    gapActions: string;
    weekly: string;
    colWeek: string;
    colDates: string;
    colIn: string;
    colOut: string;
    colBalance: string;
    colMovement: string;
    csvDownload: string;
    csvFailed: string;
    notCountedTitle: string;
    undatedReceivables: string;
    undatedPayables: string;
    overdueReceivables: string;
    beyondHorizon: string;
    otherCurrency: string;
    expectedOn: string;
    emptyBody: string;
    connect: string;
    loading: string;
    failed: string;
    unavailableTitle: string;
    unavailableNote: string;
    briefingTitle: string;
    briefingSubtitle: string;
    briefingVerified: string;
    briefingActionLabel: string;
    briefingLoading: string;
    simTitle: string;
    simSubtitle: string;
    simBtnSimulate: string;
    simBtnReset: string;
    simDeficitRisk: string;
    simVar95: string;
    simHireLabel: string;
    simShockLabel: string;
    simDeferLabel: string;
    simCapexLabel: string;
    simCorridor: string;
    simHide: string;
    simEdit: string;
    simHeadcountUnit: string;
    simNetSalaryLabel: string;
    simDeferHint: string;
    simCapexHint: string;
    simCalculating: string;
    simVolume: string;
    simIterationsUnit: string;
    simInsightsTitle: string;
    simWeekSuffix: string;
    simBaseBalance: string;
    simP10: string;
    simP50: string;
    simP90: string;
    simDeficitRiskShort: string;
    grpToggleIndividual: string;
    grpToggleConsolidated: string;
    grpTitle: string;
    grpSubtitle: string;
    grpEliminatedTotal: string;
    grpStartingCash: string;
    grpEliminationsTitle: string;
    grpGrossIn: string;
    grpGrossOut: string;
    grpEliminated: string;
    grpNetIn: string;
    grpNetOut: string;
    grpReason: string;
    grpCompanyCount: string;
    grpColCompany: string;
    grpColParty: string;
    grpColAmount: string;
    curveTitle: string;
    curveUnit: string;
    curveMovementUnit: string;
    curveAria: string;
    curveAriaFlat: string;
    curveZero: string;
    lowestCash: string;
    lowestHistoryNote: string;
    lowestPartialNote: string;
    lowestMovement: string;
    periodEnd: string;
    weekDetailEyebrow: string;
    weekDetailTitle: string;
    weekDetailPayments: string;
    weekDetailCollections: string;
    weekDetailChequeIn: string;
    weekChequeIn: string;
    weekChequeOut: string;
    curveCheque: string;
    weekDetailChequeOut: string;
    chequeIfCollected: string;
    chequeGapLowest: string;
    chequeGapWeek: string;
    chequeClear: string;
    chequeClearMissing: string;
    weekDetailEmpty: string;
    weekDetailItem: string;
    weekDetailLate: string;
    weekPick: string;
    openSources: string;
    answerGap: string;
    lowestSame: string;
    lowestLater: string;
    answerClear: string;
    answerClearScoped: string;
    answerPartial: string;
    answerPartialScoped: string;
    missingRent: string;
    missingPayroll: string;
    missingTax: string;
    missingAnd: string;
    answerHistory: string;
    answerHistoryScoped: string;
    leftOutSummary: string;
    leftOutNegative: string;
    roadmapNote: string;
    tagEstimated: string;
    tagAssumed: string;
    tagReasonLabel: string;
    reasonRecurring: string;
    reasonTax: string;
    reasonTaxUnverified: string;
    reasonTaxVerified: string;
    reasonDelay: string;
    reasonOverdue: string;
    reasonPlan: string;
    reasonFallback: string;
    taxUnverifiedNote: string;
    cashAsOf: string;
    staleTitle: string;
    staleBody: string;
    staleUpload: string;
    cashAsOfAccounts: string;
    lastKnownBalance: string;
    lastKnownAsOf: string;
    staleVerdict: string;
    staleVerdictUpload: string;
    staleWeeksNote: string;
    leftOutLine: string;
    leftOutUpload: string;
    leftOutUnnamed: string;
    basisKnown: string;
    basisEstimated: string;
    basisAssumed: string;
    awaitingTitle: string;
    awaitingRows: string;
    awaitingDocuments: string;
    awaitingOpen: string;
    heldReview: string;
    runwayTitle: string;
    runwayUnavailable: string;
    runwayMonths: string;
    runwayBeyond: string;
    runwayUnknown: string;
    runwayStaleText: string;
    runwayCritical: string;
    runwayWarning: string;
    runwayAssumed: string;
    runwayHow: string;
    runwayAssumedHint: string;
    runwayDetails: string;
    accountsTitle: string;
    accountBehind: string;
    otherCurrencyBalancesTitle: string;
    otherCurrencyBalancesNote: string;
    unprovenTitle: string;
    unprovenNote: string;
    openingAssumed: string;
    accountQuestionLink: string;
    identityUncertainNote: string;
    runwayAttention: string;
    runwayUploadLink: string;
    reasonTaxMerged: string;
    sourcesLabel: string;
    gapTitleKnownOnly: string;
    answerGapNoReceivables: string;
    runwayUnderMonth: string;
    runwayCashGone: string;
    runwayCashGoneAssumed: string;
  };
  takvim: {
    title: string;
    subtitle: string;
    needBalance: string;
    connect: string;
    noPayables: string;
    weekLabel: string;
    closing: string;
    earlier: string;
    later: string;
    reset: string;
    lowestBase: string;
    lowestScenario: string;
    difference: string;
    moved: string;
    readOnlyHint: string;
    dragHint: string;
    toRoute: string;
    byPlan: string;
    failed: string;
    send: string;
    apply: string;
    sent: string;
    applied: string;
    sendNote: string;
    sendFailed: string;
    toDate: string;
  };
  onay: {
    title: string;
    subtitle: string;
    empty: string;
    failed: string;
    movement: string;
    candidate: string;
    dueOn: string;
    noCounterparty: string;
    accountAskedHere: string;
    accountAskedThere: string;
    accountSame: string;
    accountOther: string;
    accountNote: string;
    duplicateHint: string;
    actionFailed: string;
    oneTapStart: string;
    oneTapLabel: string;
    oneTapCounter: string;
    oneTapPrompt: string;
    oneTapSkip: string;
    oneTapBack: string;
    oneTapDoneLabel: string;
    oneTapDoneTitle: string;
    oneTapDoneBody: string;
    oneTapSkippedTitle: string;
    oneTapSkippedBody: string;
    oneTapRoute: string;
    kindSettlement: string;
    kindDuplicate: string;
    kindPlan: string;
    planTitle: string;
    planHint: string;
    planMove: string;
    planBy: string;
    planApprove: string;
    planReject: string;
    planWithdraw: string;
    planReason: string;
    planWaiting: string;
    actionNotConnected: string;
    accountQuestionsTitle: string;
    accountQuestionsBody: string;
    accountQuestionAsk: string;
    accountQuestionSame: string;
    accountQuestionDifferent: string;
    accountQuestionOwnerOnly: string;
    accountQuestionFailed: string;
  };
  ooda: {
    label: string;
    eyebrow: string;
    motto: string;
    steps: { letter: string; verb: string; title: string; href: string }[];
  };
  menu: {
    groups: {
      hafta: string;
      ayarlar: string;
      deneysel: string;
    };
    /** The one-line notice shown on every experimental screen. */
    experimentalNotice: string;
    /** What a pilot company reads when it opens an experimental screen by address. */
    closedInPilot: string;
    more: string;
    items: {
      takvim: string;
      onay: string;
      baslangic: string;
      commandCenter: string;
      buHafta: string;
      nakitRadari: string;
      cekSenet: string;
      bulten: string;
      kurumsallasma: string;
      iliskiliTaraf: string;
      dashboard: string;
      baglan: string;
      upload: string;
      pnl: string;
      cashflow: string;
      forecast: string;
      budget: string;
      tax: string;
      trends: string;
      anomalies: string;
      transactions: string;
      monteCarlo: string;
      workingCapital: string;
      breakEven: string;
      cohort: string;
      cfo: string;
      cto: string;
      ceo: string;
      cmo: string;
      coo: string;
      chro: string;
      risk: string;
      cascade: string;
      compliance: string;
      audit: string;
      sensitivity: string;
      tetikler: string;
      chat: string;
      reports: string;
      intelligence: string;
      simulation: string;
      integrations: string;
      templates: string;
      trVertical: string;
      smmm: string;
      smmmOnay: string;
      billing: string;
      alerts: string;
      workspace: string;
      pilot: string;
      kararlar: string;
      customers: string;
      privacy: string;
      bekleyenKayitlar: string;
    };
  };
  buHafta: {
    title: string;
    subtitle: string;
    loading: string;
    failed: string;
    retry: string;
    cashTitle: string;
    cashOpenRadar: string;
    cashConnect: string;
    briefingTitle: string;
    briefingNone: string;
    payablesTitle: string;
    payablesEmpty: string;
    payablesDue: string;
    partlyEstimated: string;
    payablesLate: string;
    payablesLateNote: string;
    proposeDate: string;
    receivablesTitle: string;
    receivablesEmpty: string;
    heldInvoicesAnswer: string;
    overdueOrderRule: string;
    overdueNotCounted: string;
    receivablesWeek: string;
    receivablesOverdue: string;
    daysLate: string;
    overdueTag: string;
    dueOn: string;
    noName: string;
    waitingTitle: string;
    waitingOpen: string;
    notIncludedTitle: string;
    notIncludedEmpty: string;
    otherCurrencyTitle: string;
    otherCurrencyNote: string;
    otherReceivable: string;
    otherPayable: string;
    otherRecurring: string;
    otherTax: string;
    otherCount: string;
    otherBalances: string;
    othersWithoutAmount: string;
    ageing1: string;
    ageing2: string;
    ageing3: string;
    ageingUnknown: string;
    ageingUnknownNote: string;
    ageingCount: string;
    ageingCountOne: string;
    dueDate: string;
    chaseAction: string;
    chaseNoteLabel: string;
    chaseSave: string;
    chaseCancel: string;
    chaseSaving: string;
    chaseDone: string;
    chaseStatement: string;
    chaseUndo: string;
    chaseFailed: string;
    chaseUndoFailed: string;
    chasesFailed: string;
    chasePromiseLabel: string;
    chasePrivacyHint: string;
    chaseAgain: string;
    chasePromise: string;
    promisePassed: string;
    promiseMatched: string;
    chaseHistory: string;
    chaseHistoryCalled: string;
    chaseHistoryWithdrawn: string;
    sortPromisePassed: string;
    customerDelay: string;
    delayAfter: string;
    delayBefore: string;
    delayOnDue: string;
    promisesTitle: string;
    promisesEmpty: string;
    promisesThisWeek: string;
    promisesBroken: string;
    promisesBrokenNote: string;
    promisesKept: string;
    promisesKeptNote: string;
    promisesPromisedOn: string;
    promisesMatchedOn: string;
    promisesDaysSince: string;
    promisesMoved: string;
    promisesRecordedBy: string;
    promisesTotal: string;
    promisesFailed: string;
  };
  reminder: {
    sectionTitle: string;
    sectionNote: string;
    loading: string;
    failed: string;
    retry: string;
    empty: string;
    selectCustomer: string;
    selectedCount: string;
    openOne: string;
    openSelected: string;
    openFromRow: string;
    itemCount: string;
    maxLate: string;
    notSuggestedShort: string;
    lastPrepared: string;
    dialogTitle: string;
    dialogDescription: string;
    step: string;
    next: string;
    finish: string;
    close: string;
    toneLabel: string;
    tones: {
      nazik: string;
      ikinci: string;
      son: string;
    };
    toneNote: string;
    promiseUpcoming: string;
    promisePassed: string;
    promiseSeveral: string;
    promiseNote: string;
    showAnyway: string;
    subjectLabel: string;
    bodyLabel: string;
    editedNote: string;
    resetText: string;
    copy: string;
    copied: string;
    copyFailed: string;
    openMail: string;
    openWhatsapp: string;
    linksNote: string;
    recordFailed: string;
    fullTableTitle: string;
    fullTableNote: string;
    copyTable: string;
    basisTitle: string;
    basisNote: string;
    basisDocument: string;
    basisNoDocument: string;
    basisDue: string;
    basisIssued: string;
    basisDays: string;
    basisInMessage: string;
    basisOnlyTable: string;
    basisTruncated: string;
    totalsTitle: string;
    totalLine: string;
    unknownsTitle: string;
    unknown: {
      document_no_missing: string;
      no_due_date: string;
      payment_note: string;
      partly_paid: string;
      promise_dates_differ: string;
      earlier_reminder_not_recorded: string;
      contact_not_held: string;
      contact_email_not_held: string;
      contact_phone_not_held: string;
      dispute_not_tracked: string;
    };
    noItems: string;
    noCustomer: string;
    draftFailed: string;
    historyTitle: string;
    historyEmpty: string;
    historyLine: string;
    historyBy: string;
    actions: {
      copied: string;
      mail_opened: string;
      whatsapp_opened: string;
    };
    historyNote: string;
  };

  cekSenet: {
    title: string;
    subtitle: string;
    payableTitle: string;
    receivableTitle: string;
    groupOverdue: string;
    groupThisWeek: string;
    groupNext30: string;
    groupLater: string;
    groupUndated: string;
    groupMatched: string;
    statusNotDue: string;
    statusDueToday: string;
    statusOverdueUnmatched: string;
    statusMatched: string;
    statusNoDueDate: string;
    proposedMatch: string;
    ownerStated: string;
    kindCheque: string;
    kindNote: string;
    totalsHeading: string;
    totalLine: string;
    noneInDirection: string;
    empty: string;
    emptyReadOnly: string;
    add: string;
    fType: string;
    fDirection: string;
    dirPayable: string;
    dirReceivable: string;
    fCounterparty: string;
    fAmount: string;
    fCurrency: string;
    fDue: string;
    fBank: string;
    fNumber: string;
    fNote: string;
    choose: string;
    amountHint: string;
    amountInvalid: string;
    formStatement: string;
    save: string;
    saving: string;
    dismiss: string;
    saveFailed: string;
    cancelAction: string;
    cancelReason: string;
    cancelSave: string;
    cancelNote: string;
    cancelFailed: string;
    cashTitle: string;
    radarIncluded: string;
    radarIncludedGiven: string;
    weekFact: string;
    weekBalance: string;
    radarSource: string;
    negative: string;
    notInCurrency: string;
    notInNoDate: string;
    notInOther: string;
    weekDue: string;
    weekDueLater: string;
    balanceUnknown: string;
    noDueSoon: string;
    radarFailed: string;
    weekLine: string;
    weekLineLink: string;
    weekLineFailed: string;
    bulkOpen: string;
    bulkTitle: string;
    bulkIntro: string;
    bulkPasteLabel: string;
    bulkFileLabel: string;
    bulkTemplateXlsx: string;
    bulkTemplateCsv: string;
    bulkTemplateFailed: string;
    bulkPreview: string;
    bulkReading: string;
    bulkNothing: string;
    bulkColNo: string;
    bulkColTick: string;
    bulkColBank: string;
    bulkColNumber: string;
    bulkColStatus: string;
    bulkStatusOk: string;
    bulkStatusMissing: string;
    bulkStatusUnreadable: string;
    bulkStatusDuplicate: string;
    bulkRowTick: string;
    bulkRecheck: string;
    bulkRechecking: string;
    bulkDirty: string;
    bulkSummary: string;
    bulkDuplicateNote: string;
    bulkAllOrNone: string;
    bulkConfirm: string;
    bulkAdding: string;
    bulkDone: string;
    bulkBack: string;
    bulkClose: string;
  };
  bulten: {
    title: string;
    subtitle: string;
    week: string;
    loading: string;
    failed: string;
    emptyTitle: string;
    emptyBody: string;
    connect: string;
    fallbackNote: string;
    unknownBalance: string;
    answerTitle: string;
    done: string;
    deferred: string;
    dismissed: string;
    saving: string;
    saved: string;
    saveFailed: string;
    radarCounted: string;
    radarCountedOnlyInvoices: string;
    radarCountedRecurring: string;
    radarCountedTax: string;
    radarNotCounted: string;
    radarNotCountedNone: string;
    radarFullList: string;
    radarLink: string;
    eyebrow: string;
    statToday: string;
    statNet: string;
    statEnd: string;
    statEndWithoutLate: string;
    statNext: string;
    routeTitle: string;
    routeLink: string;
    approvalsTitle: string;
    approvalsBody: string;
    approvalsLink: string;
    noApprovals: string;
    release: {
      title: string;
      week: string;
      heldAccountant: string;
      heldOwner: string;
      sending: string;
      sent: string;
      alreadyReleased: string;
      action: string;
      confirmTitle: string;
      confirmBody: string;
      confirm: string;
      cancel: string;
      forbidden: string;
      failed: string;
      changedTitle: string;
      changedBody: string;
      changedConfirm: string;
      changeLine: string;
    };
    savedDoneUnverified: string;
    recorded: string;
    previousAnswer: string;
    lastWeekAnswer: string;
    earlierAnswer: string;
    carriedAnswer: string;
    change: string;
  };
  reviewQueue: {
    title: string;
    body: string;
    approve: string;
    approveNamed: string; // {file}
    approveEffect: string;
    fileLabel: string; // {file}
    noFile: string;
    reject: string;
    ownerOnly: string;
    status: string;
    heldNotice: string;
    technicalStatus: string;
    technicalStatusNamed: string; // {steps}
    technicalSteps: Record<string, string>;
    technicalAction: string;
    goToQueue: string;
  };
  ruleFeedback: {
    badgeRule: string;
    badgeRuleHint: string;
    badgeEdit: string;
    badgeEditHint: string;
    bannerTitle: string;
    bannerBody: string;
    rerun: string;
    rerunning: string;
    queued: string;
    partial: string;
    dismiss: string;
  };
  authAtlas: {
    ariaLabel: string;
    caption: string;
    ledger: string;
    invoices: string;
    bank: string;
    cfo: string;
    risk: string;
    ceo: string;
    verifier: string;
    decision: string;
  };
  demo: {
    preparing: string;
    failedRetry: string;
    sandboxTag: string;
    bannerTitle: string;
    bannerBody: string;
    specPnl: string;
    specAnomalies: string;
    specMonteCarlo: string;
    starting: string;
    startSample: string;
    startFailed: string;
    sampleLabel: string;
    sampleApprovedNote: string;
  };
  decisionPacket: {
    unavailable: string;
    unavailableReason: string; // {reason}
    noData: string;
    assumptionBased: string;
    unknownFigure: string;
    revenueYear: string;
    revenueOfPeriod: string; // {period}
    periodRange: string; // {from}, {to}
    topExpense: string;
    categories: Record<string, string>;
  };
  macroStress: {
    title: string;
    subtitle: string;
    sourceTag: string;
    refresh: string;
    usdTry: string;
    eurTry: string;
    policyRate: string;
    inflation: string;
    paramsTitle: string;
    usdShock: string;
    eurShock: string;
    rateDelta: string;
    delayDays: string;
    daysValue: string;
    outputTitle: string;
    stressedRunway: string;
    runwayDelta: string;
    monthsValue: string;
    noRunwayLimit: string;
    runwayUnknown: string;
    unavailable: string;
    sourceUnavailable: string;
    cashTurnsNegative: string;
    monthlyIncrease: string;
    perMonth: string;
    recsTitle: string;
    noBaseline: string;
    loadError: string;
    estimateBasis: string;
    assumptionsNote: string;
    risk: {
      CRITICAL: string;
      HIGH: string;
      MODERATE: string;
      LOW: string;
      CASH_NEGATIVE: string;
    };
    recs: {
      fx_contracts_to_try: string;
      fx_hedge: string;
      fixed_rate_loans: string;
      early_payment_discount: string;
    };
  };
  analytics: {
    macro: {
      title: string;
      policyRate: string;
      inflation: string;
      ufe: string;
      repoRate: string;
      loadError: string;
      wacc: string;
      noData: string;
    };
    benchmark: {
      title: string;
      percentiles: string;
      strengths: string;
      improvements: string;
      loadError: string;
      metricNames: {
        gross_margin: string;
        net_margin: string;
        ebitda_margin: string;
        opex_to_revenue: string;
      };
      positions: {
        bottom_25: string;
        p25_p50: string;
        p50_p75: string;
        top_25: string;
      };
      noData: string;
      company: string;
    };
    loadError: string;
    title: string;
    subtitle: string;
    refresh: string;
    errorTitle: string;
    emptyTitle: string;
    emptyBody: string;
    info: string;
  };
  commandCenter: {
    title: string;
    subtitle: string;
    generateDeck: string;
    conflicts: string;
    turkeyPackHint: string;
    deckNoJob: string;
    deckGenerated: string;
    deckSynthesis: string;
    deckFailed: string;
    relNow: string;
    relMins: string;
    relHours: string;
    relDays: string;
    nodeRunning: string;
    nodeWaiting: string;
    pipelineRunning: string;
    pipelineDone: string;
    domainAnalyses: string;
    ceoSynthesis: string;
    deckReady: string;
    pdfError: string;
    pdfAria: string;
    pdfDownloading: string;
    pdfDownload: string;
  };
  billing: {
    title: string;
    subtitle: string;
    monthly: string;
    yearly: string;
    currentPlan: string;
    selectPlan: string;
    redirecting: string;
    managePortal: string;
    perMonth: string;
    perYear: string;
    yourPlan: string;
    uploadsLine: string;
    noCheckout: string;
    askInviter: string;
    contactLine: string;
  };
  musavirPaketi: {
    title: string;
    subtitle: string;
    monthLabel: string;
    chooseMonth: string;
    preview: string;
    previewing: string;
    download: string;
    downloading: string;
    previewError: string;
    downloadError: string;
    sheetsTitle: string;
    rowsCount: string;
    noRows: string;
    gapsTitle: string;
    gapsNone: string;
    gapsHint: string;
    count: string;
    askLabel: string;
    sheetLabel: string;
    monthClosed: string;
    monthOpen: string;
    notSent: string;
  };
  periodLock: {
    title: string;
    subtitle: string;
    none: string;
    closedLabel: string;
    chooseLabel: string;
    choose: string;
    close: string;
    confirm: string;
    loadError: string;
    closeError: string;
  };
  roleGate: {
    redirected: string;
    noUpload: string;
    needContribute: string;
    needWrite: string;
    needDecide: string;
    forbidden: string;
    noSection: string;
    backToWeek: string;
    loadFailed: string;
    noSectionRole: string;
    accountantAct: Record<"accountant" | "ownBooks" | "accountantExists" | "noRole", string>;
    closePeriod: {
      accountant: string;
      ownBooks: string;
      accountantExists: string;
      noRole: string;
    };
    needProposeAccountant: string;
  };
  accountantAccess: {
    title: string;
    intro: string;
    emailLabel: string;
    emailPlaceholder: string;
    seesTitle: string;
    seesCash: string;
    seesWeek: string;
    seesMoney: string;
    seesBulletin: string;
    cannotTitle: string;
    cannotChange: string;
    cannotApprove: string;
    cannotUpload: string;
    cannotMonthEnd: string;
    removable: string;
    confirmLabel: string;
    send: string;
    sending: string;
    sent: string;
    failed: string;
    membersTitle: string;
    membersEmpty: string;
    removeAccess: string;
    removeAria: string;
    removeConfirm: string;
    removeFailed: string;
    readOnlyNotice: string;
  };
  smmmCalendar: {
    title: string;
    subtitle: string;
    unverified: string;
    appliesUnknown: string;
    ruleVerified: string;
    ruleUnverified: string;
    empty: string;
    noHistory: string;
    loadError: string;
  };
  learnedRules: {
    title: string;
    subtitle: string;
    empty: string;
    inForce: string;
    notYet: string;
    times: string;
    delete: string;
    deleteAria: string;
    confirm: string;
    loadError: string;
    deleteError: string;
  };
  decisionGuards: {
    untitledCompany: string;
    reasonNotGiven: string;
    reject: {
      title: string;
      hint: string;
      reasonLabel: string;
      confirm: string;
      cancel: string;
      failed: string;
    };
    currencyChange: {
      title: string;
      body: string;
      bodyUnchosen: string;
      kept: string;
      noRate: string;
      undo: string;
      confirm: string;
      cancel: string;
      checkFailed: string;
    };
  };
  orgSwitcher: {
    trigger: string;
    menuLabel: string;
    heading: string;
    pick: string;
    failed: string;
    roles: Record<string, string>;
  };
  upload: {
    title: string;
    subtitle: string;
    sampleStatements: {
      title: string;
      body: string;
      tl: string;
      usd: string;
    };
    modeTabs: {
      aria: string;
      single: string;
      batch: string;
    };
    clientBanner: {
      fileFor: string;
      selectedClient: string;
      change: string;
    };
    dropzone: {
      aria: string;
      analyzing: string;
      hint: string;
      sources: string;
      limits: string;
      unsupported: string;
    };
    error: {
      processFailed: string;
      serverError: string;
      uploadFailed: string;
      formatsLabel: string;
      maxSizeLabel: string;
      supportedExports: string;
      retryAsCsv: string;
    };
    health: {
      excellent: string;
      good: string;
      fair: string;
      poor: string;
      critical: string;
    };
    issues: {
      errors: string;
      warnings: string;
      infos: string;
      showLess: string;
      showMore: string;
    };
    mapping: {
      heading: string;
      hint: string;
      confirm: string;
      needDateAmount: string;
      nullShare: string;
      fields: {
        none: string;
        date: string;
        amount: string;
        description: string;
        category: string;
        reference: string;
      };
    };
    review: {
      regionAria: string;
      encodingOk: string;
      encodingOther: string;
      encodingTitle: string;
      delimiter: string;
      differentFile: string;
      uploadAnyway: string;
    };
    uploading: {
      heading: string;
      body: string;
    };
    done: {
      heading: string;
      body: string;
      goTo: string;
    };
  };
  csvInput: {
    placeholder: string;
    sampleData: string;
    hide: string;
    edit: string;
    chooseFile: string;
    dropAria: string;
    dataLoaded: string;
    lineCount: string;
    clickToEdit: string;
    editWord: string;
    clearData: string;
    dropHint: string;
    dropHintActive: string;
    maxFile: string;
    closeEditor: string;
  };
  empty: {
    noRoleData: string;
    enableDemo: string;
    hydration: string;
  };
  roleDashboards: {
    ceo: {
      title: string;
      description: string;
      sections: { crossDomainRiskTimeline: string };
      swot: {
        title: string;
        emptyTitle: string;
        emptyHint: string;
        readyHint: string;
        create: string;
        refresh: string;
        basis: string;
        noFigures: string;
        noItems: string;
        failed: string;
        judged: string;
        notJudged: string;
        domainNames: { cfo: string; cto: string; cmo: string; chro: string; coo: string; risk: string; compliance: string };
      };
      body: {
        risk: string;
        currentCompanyContext: string;
        newAnalysis: string;
        analysisInputs: string;
        companyName: string;
        period: string;
        preparingAnalysis: string;
        summarizeFromCfo: string;
        runAnalysis: string;
        noCfoInputHint: string;
        okrNoData: string;
        okrScorecard: {
          title: string;
          companyScore: string;
          weight: string;
          score: string;
          weightedScore: string;
          averageScore: string;
          weightedAverage: string;
          measuredCount: string;
        };
        refreshingSummary: string;
        refreshExecutiveSummary: string;
        okrMeasured: string;
        okrNoScore: string;
        emptyState: string;
        synthesisFailed: string;
        notStored: { no_company: string; read_only: string; held_for_review: string; failed: string };
        unknownError: string;
        downloadBoardDeckPdf: string;
        downloadOnePagerPdf: string;
        downloading: string;
      };
    };
    cto: {
      title: string;
      description: string;
      sections: {
        infrastructureCost: string;
        technicalDebt: string;
        incidentReliability: string;
        engineeringVelocity: string;
      };
      body: {
        totalSpend: string;
        estWaste: string;
        wasteAssumption: string;
        momChange: string;
        drivers: string;
        services: string;
        topCostDrivers: string;
        debtScore: string;
        commits: string;
        contributors: string;
        churnRate: string;
        hotspotFiles: string;
        changes: string;
        busFactorRisk: string;
        total: string;
        slaBreaches: string;
        trend: string;
        trendingUp: string;
        trendingDown: string;
        stable: string;
        notEnoughSprints: string;
        trendNoData: string;
        avgVelocity: string;
        predictability: string;
        carryover: string;
        pts: string;
        sprintCompletionRate: string;
        inputFields: {
          cloudBillingCsv: string;
          gitLog: string;
          incidentCsv: string;
          sprintCsv: string;
        };
        formHint: string;
        fillWithSample: string;
        analyzing: string;
        runAnalysis: string;
        healthScoreHeading: string;
        missingInputs: string;
        missingInputNames: { infra: string; infra_mom: string; tech_debt: string; incidents: string; mttr: string; velocity: string; velocity_trend: string; };
        healthLabels: {
          good: string;
          watch: string;
          risky: string;
          critical: string;
        };
        noData: string;
        startHeading: string;
        newAnalysis: string;
      };
    };
    cmo: {
      title: string;
      description: string;
      sections: { campaignPerformance: string; leadFunnel: string; retentionLtv: string };
      body: {
        overallRoas: string;
        roasHelp: string;
        avgAcquisitionCost: string;
        cacHelp: string;
        totalSpend: string;
        attributedRevenue: string;
        conversions: string;
        byChannel: string;
        topCampaigns: string;
        campaignsNeedingReview: string;
        spend: string;
        funnelLeads: string;
        funnelMqls: string;
        funnelSqls: string;
        funnelWon: string;
        conversion: string;
        overallConversion: string;
        avgSalesCycle: string;
        days: string;
        bottleneckStage: string;
        bySource: string;
        sourceSummary: string;
        retention30d: string;
        retention90d: string;
        monthlyChurn: string;
        avgLtv: string;
        ltvCacRatio: string;
        retentionTrend: string;
        cohortsAnalyzed: string;
        bestCohort: string;
        worstCohort: string;
        retention: string;
        trendImproving: string;
        trendDeclining: string;
        trendStable: string;
        cmoSummary: string;
        marketingHealth: string;
        growthEfficiency: string;
        topRisks: string;
        quickWins: string;
        effortLabel: string;
        companyName: string;
        period: string;
        campaignCsvLabel: string;
        funnelCsvLabel: string;
        cohortCsvLabel: string;
        validationError: string;
        analyzing: string;
        runAnalysis: string;
        csvPasteHeading: string;
        pipelineError: string;
      };
    };
    chro: {
      title: string;
      description: string;
      sections: {
        headcountOverview: string;
        attritionAnalysis: string;
        compensationAnalysis: string;
        hrHealthSummary: string;
      };
      body: {
        totalHeadcount: string;
        totalFte: string;
        recentHires: string;
        avgTenure: string;
        yrs: string;
        netChange: string;
        byDepartment: string;
        avg: string;
        noAlerts: string;
        totalAttritions: string;
        voluntary: string;
        earlyRate: string;
        unknownTenure: string;
        attritionCost: string;
        attritionCostAssumption: string;
        topDepartureReasons: string;
        totalPayroll: string;
        avgSalary: string;
        equityBurn: string;
        benefitsCost: string;
        belowMarket: string;
        aboveMarket: string;
        byLevel: string;
        employees: string;
        employeeOne: string;
        hrScore: string;
        topHrRisks: string;
        scoreScaleNote: string;
        quickWins: string;
        effort: string;
        effortLevel: { low: string; medium: string; high: string };
        validationError: string;
        unknownError: string;
        csvManualHeading: string;
        companyName: string;
        period: string;
        headcountCsvLabel: string;
        attritionCsvLabel: string;
        compensationCsvLabel: string;
        analyzing: string;
        runAnalysis: string;
        pipelineError: string;
      };
    };
    coo: {
      title: string;
      description: string;
      sections: {
        bottlenecks: string;
        tocAnalysis: string;
        overdueTickets: string;
        atRiskTickets: string;
      };
      body: {
        cycleTimeAxis: string;
        throughputAxis: string;
        bottlenecksSeries: string;
        constraintLabels: { [key: string]: string };
        impactScore: string;
        overdueTicketsLine: string;
        trendExplanation: string;
        colTicket: string;
        colTitle: string;
        colAssigned: string;
        colRemainingHours: string;
        colUrgency: string;
        colPriority: string;
        timeExpired: string;
        near: string;
        watching: string;
        validationError: string;
        csvManualHeading: string;
        companyName: string;
        period: string;
        processesCsvLabel: string;
        slaCsvLabel: string;
        analyzing: string;
        runAnalysis: string;
        noResults: string;
        errorPrefix: string;
        tocDefault: string;
      };
    };
    cfo: {
      title: string;
      description: string;
      sections: {
        pnlSummary: string;
        cashFlow: string;
        forecast: string;
        opex: string;
        reports: string;
        alerts: string;
        related: string;
      };
      body: {
        pnlSubtitle: string;
        revenue: string;
        grossProfit: string;
        ebitda: string;
        netProfit: string;
        totalCogs: string;
        margin: string;
        cfoComment: string;
        noExpenseData: string;
        amount: string;
        cashFlowSubtitle: string;
        netChange: string;
        operating: string;
        investing: string;
        financing: string;
        monthlyCashMovement: string;
        chartLegendAria: string;
        inflow: string;
        outflow: string;
        forecastSubtitle: string;
        colScenario: string;
        colNet12: string;
        colAssumption: string;
        netNotComputed: string;
        forecastNotComputed: string;
        pnlNotComputed: string;
        cashflowNotComputed: string;
        companyCashTitle: string;
        companyCashNote: string;
        companyCashLink: string;
        fileScope: string;
        reportsEmpty: string;
        reportsSubtitle: string;
        download: string;
        downloadAria: string;
        showAll: string;
        alertsSubtitle: string;
        alertsLoadFailed: string;
        loadingAria: string;
        emptyHeading: string;
        emptyBody: string;
        uploadData: string;
        lastAnalysis: string;
        transactionCount: string;
        pnlDetail: string;
        cashFlowLink: string;
        opexSubtitle: string;
        related: {
          forecast: string;
          budget: string;
          anomalies: string;
          tax: string;
          whatIf: string;
          comparison: string;
          ceo: string;
          risk: string;
        };
      };
    };
  };
  decisionBrief: {
    title: string;
    empty: string;
    rebuild: string;
    rebuildAria: string;
    reportingPeriod: string;
    vsPrior: string;
    awaitingReview: string;
    cleared: string;
    approve: string;
    approving: string;
    findings: string;
    confidence: string;
    recommendation: string;
    whatIf: string;
    runSimulation: string;
    conflicts: string;
    gateHeld: string;
    domains: { [key: string]: string };
  };
  pnl: {
    title: string;
    subtitle: string;
    /** Shown when the page opened the newest analysis by itself: the figures are one file's, not the company's. */
    singleFile: string;
    singleFileUnnamed: string;
    coverage: {
      scopeFile: string;
      scopeLedger: string;
      covers: string;
      monthsWithData: string;
      noMovement: string;
      gaps: string;
      unknown: string;
    };
    kpi: {
      revenue: string;
      totalIncome: string;
      grossProfit: string;
      ebitda: string;
      netIncome: string;
      margin: string;
    };
    waterfall: {
      heading: string;
      flow: string;
      amount: string;
      revenue: string;
      cogs: string;
      netIncome: string;
    };
    opex: {
      heading: string;
      total: string;
      amount: string;
      labels: { [key: string]: string };
    };
    statement: {
      heading: string;
      subtitle: string;
      aria: string;
      colLine: string;
      colAmount: string;
      revenue: string;
      cogs: string;
      grossProfit: string;
      grossMargin: string;
      operatingExpenses: string;
      totalOpex: string;
      ebitda: string;
      ebitdaMargin: string;
      netIncome: string;
      netMargin: string;
      cfoCommentary: string;
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
    benchmark: {
      title: string;
      subtitle: string;
      sector: string;
      refresh: string;
      refreshing: string;
      loading: string;
      median: string;
      vsMedian: string;
      recommendation: string;
      source: string;
      percentile: {
        top25: string;
        p50p75: string;
        p25p50: string;
        bottom25: string;
      };
      sectors: { [key: string]: string };
      metrics: { [key: string]: string };
    };
  };
  cashflow: {
    title: string;
    metrics: {
      operating: string;
      investing: string;
      financing: string;
      netChange: string;
    };
    monthly: {
      heading: string;
      subtitle: string;
      empty: string;
      seriesIn: string;
      seriesOut: string;
    };
    net: {
      heading: string;
      subtitle: string;
      series: string;
    };
    table: {
      aria: string;
      colMonth: string;
      colIn: string;
      colOut: string;
      colNet: string;
      colFlow: string;
      colBalance: string;
      projected: string;
      breakdown: string;
      total: string;
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
  };
  baglan: {
    title: string;
    subtitle: string;
    areas: { [key: string]: string };
    dropzone: {
      aria: string;
      reading: string;
      hint: string;
      formats: string;
    };
    uploadFailed: string;
    linkedPages: string;
    eyebrow: string;
    onizleme: {
      "title": string;
      "intro": string;
      "confirm": string;
      "confirming": string;
      "cancel": string;
      "cannotConfirm": string;
      "stale": string;
      "formatTitle": string;
      "formatTypes": {
        "xlsx": string;
        "xls": string;
        "xls_metin": string;
        "csv": string;
        "txt": string;
        "mt940": string;
        "other": string;
      };
      "encodingOk": string;
      "encodingBad": string;
      "encodingTitle": string;
      "delimiter": string;
      "delimiters": {
        ";": string;
        ",": string;
        "\t": string;
        "|": string;
      };
      "sheet": string;
      "sheets": string;
      "headerRow": string;
      "statements": string;
      "hiddenSheets": string;
      "columnsTitle": string;
      "columnKept": string;
      "fields": {
        "tarih": string;
        "açıklama": string;
        "borç": string;
        "alacak": string;
        "bakiye": string;
        "tutar": string;
        "giriş": string;
        "çıkış": string;
        "para birimi": string;
        "hesap": string;
        "cari": string;
        "vade": string;
        "fatura no": string;
        "kalan": string;
        "tür": string;
        "tip": string;
      };
      "countsTitle": string;
      "counts": {
        "read": string;
        "accepted": string;
        "waiting": string;
        "duplicate": string;
        "fresh": string;
        "unaccounted": string;
        "possible": string;
        "mayBeBefore": string;
      };
      "skippedTitle": string;
      "skipped": {
        "bos": string;
        "baslik_tekrari": string;
        "ozet_satiri": string;
        "gecis_kapanis_kaydi": string;
        "baska_sayfanin_tekrari": string;
      };
      "skippedExamples": string;
      "waitingTitle": string;
      "countsNote": string;
      "waitingNote": string;
      "linesSuffix": string;
      "unknownIssue": string;
      "issues": {
        "amount_unreadable": string;
        "amount_uncertain": string;
        "amount_zero": string;
        "date_unreadable": string;
        "date_ambiguous": string;
        "currency_unknown": string;
        "currency_unreadable": string;
        "direction_unknown": string;
        "direction_file_unknown": string;
        "balance_mismatch": string;
        "balance_outside_chain": string;
        "balance_chain_start": string;
        "summary_suspect": string;
        "opening_or_deposit": string;
        "opening_or_withdrawal": string;
        "opening_or_movement": string;
        "line_unreadable": string;
        "malformed_row": string;
        "sheet_conflict": string;
        "confidence_unknown": string;
        "confidence_low": string;
        "due_date_unreadable": string;
        "document_held_together": string;
      };
      "currencyTitle": string;
      "currencyCodes": string;
      "currencyMixed": string;
      "currencyNone": string;
      "currencyNoneConfirmed": string;
      "currencyAssumed": string;
      "dateRange": string;
      "totalsTitle": string;
      "totalsNote": string;
      "totalsIncome": string;
      "totalsExpense": string;
      "totalsCount": string;
      "totalsUnknownCurrency": string;
      "totalsUnsummed": string;
      "totalsWaiting": string;
      "totalsWaitingIn": string;
      "totalsWaitingOut": string;
      "totalsWaitingUnknown": string;
      "columnRecon": {
        "ok": string;
        "off": string;
        "between": string;
        "openingWaits": string;
        "openingWaitsOff": string;
        "openingWaitsBetween": string;
        "partial": string;
        "partialOff": string;
        "partialBetween": string;
        "skippedSteps": string;
        "firstLine": string;
        "cannot": string;
        "reasons": {
          "bakiye_sutunu_yok": string;
          "bakiye_her_satirda_yok": string;
          "yon_ya_da_tutar_belirsiz": string;
          "yon_bakiyeden": string;
          "sira_belirsiz": string;
          "birden_cok_para_birimi": string;
          "para_birimi_okunamadi": string;
          "birden_cok_sayfa": string;
          "yanit_bekleyen_satir_var": string;
        };
      };
      "reconTitle": string;
      "recon": {
        "tutuyor": string;
        "tutmuyor": string;
        "hesaplanamadi": string;
        "hesaplanamadiSatir": string;
        "hesaplanamadiHareket": string;
        "unknownLines": string;
        "yanitBekliyor": string;
        "heldIncluded": string;
        "linesMore": string;
      };
      "reconReasons": {
        "acilis_ya_da_kapanis_bakiyesi_eksik_ya_da_birden_fazla": string;
        "acilis_veya_kapanis_bakiyesi_yok": string;
        "bakiye_tutari_okunamadi": string;
        "acilis_ve_kapanis_para_birimi_farkli": string;
        "birden_cok_para_birimi_bakiye_hangisinde_belli_degil": string;
        "yonu_ya_da_tutari_belirsiz_satir_var": string;
        "okunamayan_hareket": string;
        "yanit_bekleyen_satir_var": string;
      };
      "possibleDup": {
        "title": string;
        "note": string;
        "summary": string;
        "shown": string;
        "line": string;
        "noLine": string;
        "twinFile": string;
        "twinRecords": string;
        "badge": string;
      };
      "columnDecisions": {
        "title": string;
        "heldOne": string;
        "heldMany": string;
        "order": {
          "gun_once": string;
          "ay_once": string;
        };
        "sign": {
          ",": string;
          ".": string;
        };
        "dateMajority": string;
        "decimalMajority": string;
        "dateConflict": string;
        "dateHeld": string;
        "dateNoneHeld": string;
        "decimalHeld": string;
        "decimalNoneHeld": string;
        "decimalConflict": string;
        "unknown": string;
      };
      "sampleTitle": string;
      "sampleCols": {
        "date": string;
        "description": string;
        "amount": string;
        "direction": string;
      };
      "direction": {
        "income": string;
        "expense": string;
      };
      "noValue": string;
      "warningsTitle": string;
      "warnings": {
        "para_birimi_belirtilmemis": string;
        "mutabakat_tutmuyor": string;
        "tarih_sirasi_belirsiz": string;
        "birden_cok_sayfa": string;
        "okuyucu_degisti": string;
        "satir_hesaba_katilamadi": string;
        "hesap_bilinmiyor_tekrar": string;
        "daha_once_yuklenmis_olabilir": string;
        "ileri_tarihli": string;
        "hepsi_zaten_kayitli": string;
        "okuma_notu": string;
        "iki_haneli_yil": string;
        "giris_tarihi_yok": string;
        "iptal_hareketi": string;
        "bakiye_okunamadi": string;
        "satir_okunamadi": string;
        "tarih_okunamadi": string;
        "tutar_okunamadi": string;
        "bilinmeyen_alan": string;
        "cok_ekstre": string;
        "baslangic_yok": string;
        "para_birimi_yok": string;
        "olasi_mukerrer": string;
        "sutun_karari_cogunlukla": string;
        "sutun_karari_celiskili": string;
      };
      "unknownWarning": string;
      "direct": string;
      "previewFailed": string;
    };
    recent: {
      title: string;
      empty: string;
      failed: string;
      colFile: string;
      colStatus: string;
      colArrived: string;
      statuses: { [key: string]: string };
    };
    help: {
      title: string;
      body: string;
      otherKinds: string;
      otherKindsNote: string;
    };
    records: string;
    goToPage: string;
    resultReading: string;
    resultFailed: string;
    resultNoCounts: string;
    resultHeldLink: string;
    resultQuestionLink: string;
    columnsRead: string;
    thisFile: string;
    choose: string;
    addAsThisType: string;
    email: {
      title: string;
      fetchFailed: string;
      copyFailed: string;
      refreshFailed: string;
      copyAria: string;
      refreshAddress: string;
      refreshConfirm: string;
      refresh: string;
      cancel: string;
      inboxTitle: string;
      inboxEmpty: string;
      noSubject: string;
      open: string;
      statuses: { [key: string]: string };
    };
  };
  chat: {
    title: string;
    welcomeBody: string;
    suggestions: {
      financial: string;
      cash: string;
      risk: string;
      q: {
        topExpenses: string;
        margins: string;
        ebitda: string;
        cashOutlook: string;
        runway: string;
        baseNetCash: string;
        anomalies: string;
        budgetBreaches: string;
        taxObligations: string;
      };
    };
    followups: {
      detail: string;
      improve: string;
      benchmark: string;
      actions: string;
    };
    noJob: {
      heading: string;
      body: string;
      cta: string;
    };
    copyAria: string;
    thinkingAria: string;
    clearAria: string;
    clear: string;
    sendAria: string;
    inputAria: string;
    placeholder: string;
    typing: string;
    mode: {
      toStream: string;
      toGrounded: string;
      grounded: string;
      stream: string;
      ws: string;
      sse: string;
    };
    simulation: {
      detected: string;
      done: string;
      failed: string;
      headcount: string;
      cascade: string;
      scenario: string;
    };
    errorPrefix: string;
    unknownError: string;
    disclaimer: string;
    footer: string;
  };
  budget: {
    title: string;
    subtitle: string;
    thisPeriod: string;
    summary: {
      budgeted: string;
      actual: string;
      variance: string;
      variancePct: string;
      categoriesOver: string;
    };
    chart: {
      heading: string;
      hint: string;
      tooltip: string;
    };
    table: {
      heading: string;
      colCategory: string;
      colBudget: string;
      colActual: string;
      colVariance: string;
      colStatus: string;
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
    noBudget: {
      heading: string;
      body: string;
    };
    cfoCommentary: string;
  };
  tax: {
    title: string;
    subtitle: string;
    subtitleCalendar: string;
    notComputed: { heading: string; body: string };
    legacy: { banner: string; dateNote: string };
    kpi: {
      vatNet: string;
      vatSub: string;
      withholding: string;
      salaryBase: string;
      ssi: string;
      ssiSub: string;
      corporate: string;
      effectiveRate: string;
      total: string;
      paid: string;
      paidSub: string;
    };
    calendar: {
      heading: string;
      subtitle: string;
      empty: string;
      daysLeft: string;
      today: string;
      overdue: string;
      subtitleCalendar: string;
      amountNotComputed: string;
      verified: string;
      unverified: string;
      source: string;
      applicability: string;
    };
    breakdown: {
      heading: string;
      subtitle: string;
      colLine: string;
      colAmount: string;
      rows: {
        outputVat: string;
        inputVat: string;
        netVat: string;
        grossSalary: string;
        incomeTax: string;
        ssiEmployer: string;
        payrollTax: string;
        taxableIncome: string;
        corporateEst: string;
      };
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
    noTax: {
      heading: string;
      body: string;
    };
    advisorCommentary: string;
  };
  trends: {
    title: string;
    subtitle: string;
    badges: {
      improving: string;
      declining: string;
      stable: string;
      insufficient: string;
    };
    kpi: {
      overall: string;
      monthsData: string;
      revenue: string;
      expenses: string;
      expenseUp: string;
      net: string;
    };
    mom: {
      heading: string;
      revenue: string;
      expenses: string;
      net: string;
      empty: string;
    };
    yoy: {
      heading: string;
      empty: string;
    };
    chart: {
      heading: string;
      subtitle: string;
      empty: string;
      revenue: string;
      expense: string;
      net: string;
    };
    table: {
      heading: string;
      colMonth: string;
      colRevenue: string;
      colExpense: string;
      colNet: string;
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
    noTrend: {
      heading: string;
      body: string;
    };
    cfoAnalysis: string;
  };
  comparison: {
    title: string;
    subtitle: string;
    refresh: string;
    errors: {
      jobs: string;
      compare: string;
    };
    selector: {
      heading: string;
      empty: string;
      hint: string;
      comparing: string;
      compare: string;
    };
    metrics: {
      colMetric: string;
      labels: {
        revenue: string;
        gross_profit: string;
        gross_margin: string;
        ebitda: string;
        ebitda_margin: string;
        net_income: string;
        net_margin: string;
        opex: string;
        cash_flow: string;
      };
    };
    emptyResult: {
      heading: string;
      body: string;
    };
    summary: string;
    changesHeading: string;
    chart: {
      heading: string;
      revenue: string;
      margin: string;
    };
    info: string;
  };
  sensitivity: {
    title: string;
    subtitle: string;
    noJob: {
      heading: string;
      body: string;
      cta: string;
    };
    tabs: {
      matrix: string;
      single: string;
    };
    varsLoading: string;
    labels: {
      rowVar: string;
      colVar: string;
      singleVar: string;
    };
    run: string;
    calculating: string;
    error: string;
    needAnalysis: string;
    info: {
      body: string;
      ex1: string;
      ex2: string;
      ex3: string;
    };
    heatmap: {
      heading: string;
      subtitle: string;
      showMargin: string;
      showNet: string;
      legendHigh: string;
      legendBase: string;
      legendLow: string;
      baseNet: string;
      bestCase: string;
      worstCase: string;
      marginTooltip: string;
      netTooltip: string;
    };
    single: {
      heading: string;
      subtitle: string;
      breakeven: string;
      tooltip: string;
    };
  };
  forecast: {
    title: string;
    fan: {
      heading: string;
      tip: string;
      hint: string;
      empty: string;
      band: string;
      pessimistic: string;
      optimistic: string;
      base: string;
    };
    kpi: {
      baseNet: string;
      optimisticUpside: string;
      pessimisticDownside: string;
      vsBase: string;
    };
    table: {
      heading: string;
      hint: string;
      colScenario: string;
      colNet: string;
      colAssumption: string;
      ariaLabel: string;
    };
    breakdown: {
      heading: string;
      subtitle: string;
      revenue: string;
      expenses: string;
      net: string;
    };
    empty: {
      heading: string;
      body: string;
      cta: string;
    };
  };
  integrations: {
    title: string;
    subtitle: string;
    loading: string;
    neverSynced: string;
    ago: {
      justNow: string;
      mins: string;
      hours: string;
      days: string;
    };
    card: {
      lastSync: string;
      lastCount: string;
      itemsCount: string;
      transactions: string;
      tokenExpired: string;
      confirmRemove: string;
      syncError: string;
      syncWarning: string;
      remove: string;
      removeConfirm: string;
    };
    connect: {
      heading: string;
      subtitle: string;
      cta: string;
    };
    file: {
      heading: string;
      loading: string;
      empty: string;
      dropHint: string;
      logoHint: string;
      processing: string;
      submit: string;
      success: string;
      successStarted: string;
    };
    connected: string;
    addHeading: string;
    allConnected: string;
    logs: {
      heading: string;
      historyHeading: string;
      toCfo: string;
    };
    erp: {
      heading: string;
      logoTiger: string;
      mikro: string;
    };
    csv: {
      heading: string;
      bothConnected: string;
    };
    providers: {
      parasut: { label: string; description: string };
      logo_tiger: { label: string; description: string };
      mikro: { label: string; description: string };
      netsis: { label: string; description: string };
    };
  };
  intelligence: {
    title: string;
    subtitle: string;
    refresh: string;
    goldenPath: string;
    empty: {
      heading: string;
      bodyLong: string;
      ctaCommand: string;
    };
  };
  anomalies: {
    title: string;
    subtitle: string;
    issuesFound: string;
    dismissedCount: string;
    filters: {
      all: string;
      critical: string;
      high: string;
      medium: string;
      low: string;
      ariaBy: string;
      allTypes: string;
      ariaType: string;
      clear: string;
      shown: string;
      noMatch: string;
    };
    types: {
      duplicate_payment: string;
      unusual_amount: string;
      unusual_vendor: string;
      vendor_concentration: string;
      negative_cashflow_streak: string;
      expense_spike: string;
      missing_revenue: string;
      round_number: string;
      late_payment: string;
      fx_concentration: string;
    };
    acknowledged: string;
    showAck: string;
    hideAck: string;
    dismissed: string;
    rescan: string;
    scanning: string;
    ariaRescan: string;
    restore: string;
    dismiss: string;
    ariaRestore: string;
    ariaDismiss: string;
    confidence: string;
    rca: {
      open: string;
      close: string;
      heading: string;
      analyzing: string;
      error: string;
    };
    empty: { heading: string; body: string; cta: string };
    clean: { heading: string; body: string };
  };
  reports: {
    title: string;
    subtitle: string;
    close: string;
    closePreview: string;
    download: string;
    downloadJson: string;
    downloaded: string;
    preparing: string;
    preview: string;
    previewLabel: string;
    jsonPreview: string;
    loading: string;
    error: string;
    loadError: string;
    pickAnalysis: string;
    optionLabel: string;
    scorecard: {
      title: string;
      intro: string;
      failed: string;
    };
    jsonOnly: string;
    /** What a pilot company is offered on the reports page in place of the generated analysis reports. */
    pilotSubtitle: string;
    pilotExports: { intro: string; weekLabel: string; weekNote: string; decisionsLabel: string; decisionsNote: string };
    generated: string;
    generatedPlural: string;
    empty: { heading: string; body: string; cta: string };
    types: {
      full: { label: string; description: string };
      pnl: { label: string; description: string };
      cashflow: { label: string; description: string };
      forecast: { label: string; description: string };
    };
  };
  templates: {
    title: string;
    subtitle: string;
    upload: string;
    downloadAll: string;
    templatesCount: string;
    columns: string;
    downloadFile: string;
    howto: {
      heading: string;
      step1: string;
      step2: string;
      step3: string;
      step4: string;
    };
  };
  notifications: {
    title: string;
    subtitle: string;
    levels: {
      critical: string;
      error: string;
      warning: string;
      info: string;
    };
    ago: {
      justNow: string;
      mins: string;
      hours: string;
      days: string;
    };
    priority: string;
    markRead: string;
    markAllRead: string;
    delete: string;
    prefs: {
      heading: string;
      channels: string;
      channelDashboard: string;
      channelEmail: string;
      channelSlack: string;
      minSeverity: string;
      sevInfo: string;
      sevWarning: string;
      sevCritical: string;
      slackUrl: string;
      slackTest: string;
      slackSending: string;
      slackSuccess: string;
      slackError: string;
      emailRecipients: string;
      save: string;
      saving: string;
      saved: string;
    };
    tabs: {
      all: string;
      unread: string;
      settings: string;
    };
    filters: {
      all: string;
    };
    empty: string;
    emptyUnread: string;
  };
  smmm: {
    title: string;
    subtitle: string;
    panelFallback: string;
    refresh: string;
    close: string;
    cancel: string;
    loadError: string;
    deleteConfirm: string;
    deleteError: string;
    addClientButton: string;
    odaNo: string;
    notRegistered: { body: string; cta: string };
    register: {
      title: string;
      save: string;
      saving: string;
      saveError: string;
      fields: {
        unvan: string;
        firmaAdi: string;
        vergiNo: string;
        odaNo: string;
        il: string;
        telefon: string;
      };
    };
    addClient: {
      title: string;
      submit: string;
      adding: string;
      firmaAdiRequired: string;
      addError: string;
      fields: {
        firmaAdi: string;
        firmaAdiPlaceholder: string;
        vergiNo: string;
        il: string;
        ilPlaceholder: string;
        sektor: string;
        buyukluk: string;
        notlar: string;
      };
    };
    stage: {
      veri_yok: string;
      basarisiz: string;
      onay_bekliyor: string;
      analiz_edildi: string;
      muhurlendi: string;
    };
    attention: {
      pendingEntries: string;
      reviewNeeded: string;
      noFiles: string;
      nothingPending: string;
    };
    actions: {
      analyze: string;
      analyzeAria: string;
      delete: string;
      deleteAria: string;
    };
    summary: {
      total: string;
      analyzed: string;
      awaitingYou: string;
      sealed: string;
      pendingEntries: string;
    };
    table: {
      title: string;
      count: string;
      cols: {
        firma: string;
        sektor: string;
        il: string;
        saglik: string;
        durum: string;
        sonAnaliz: string;
        islem: string;
      };
    };
    empty: { heading: string; body: string; cta: string };
  };
  smmmOnay: {
    title: string;
    subtitle: string;
    refresh: string;
    cancel: string;
    processing: string;
    loadError: string;
    pendingBadge: string;
    status: {
      bekliyor: string;
      onaylandi: string;
      duzeltildi: string;
      reddedildi: string;
    };
    filters: {
      all: string;
      bekliyor: string;
      onaylandi: string;
      duzeltildi: string;
      reddedildi: string;
    };
    bulk: {
      selectAll: string;
      confirm: string;
      approve: string;
      error: string;
    };
    duzelt: {
      title: string;
      codeLabel: string;
      codePlaceholder: string;
      nameLabel: string;
      namePlaceholder: string;
      reasonLabel: string;
      save: string;
      saving: string;
      codeRequired: string;
      nameRequired: string;
      saveError: string;
    };
    red: {
      title: string;
      reasonLabel: string;
      reasonPlaceholder: string;
      submit: string;
      reasonRequired: string;
      rejectError: string;
    };
    card: {
      noDescription: string;
      selectAria: string;
      showOriginal: string;
      hideDetails: string;
    };
    actions: {
      approve: string;
      correct: string;
      reject: string;
      approveError: string;
    };
    empty: {
      allApproved: string;
      allApprovedBody: string;
      noRecords: string;
      noRecordsBody: string;
    };
  };
  audit: {
    title: string;
    subtitle: string;
    loadSample: string;
    run: string;
    analyzing: string;
    unknownError: string;
    validationError: string;
    pipelineError: string;
    form: {
      company: string;
      period: string;
      findingsCsv: string;
      controlsCsv: string;
      coverageCsv: string;
      csvPlaceholder: string;
    };
    heatmap: {
      title: string;
      cellTooltip: string;
      cellValue: string;
      types: { design: string; operating: string };
    };
    trend: {
      title: string;
      repeat: string;
      newFindings: string;
    };
    gantt: {
      title: string;
      footer: string;
      riskLevels: { high: string; medium: string; low: string };
      tasks: {
        it: string;
        finance: string;
        hr: string;
        vendor: string;
        security: string;
      };
    };
    modal: {
      severity: string;
      status: string;
      category: string;
      owner: string;
      dueDate: string;
      daysLate: string;
      remediationStatus: string;
      close: string;
    };
    summary: {
      heading: string;
      overallScore: string;
      maturity: string;
    };
    topFindings: string;
    sort: {
      severity: string;
      dueDate: string;
      overdue: string;
    };
  };
  risk: {
    title: string;
    loading: string;
    run: string;
    noDataBody: string;
    tabs: {
      overview: string;
      matrix: string;
      cascade: string;
      categories: string;
    };
    empty: {
      heading: string;
      bodyWithData: string;
      bodyNoData: string;
      uploadCta: string;
      cta: string;
    };
    kpi: {
      posture: string;
      noMeasuredKri: string;
      red: string;
      totalCount: string;
      amber: string;
      greenCount: string;
      cascade: string;
      domainsAffected: string;
      sources: string;
    };
    lists: {
      red: string;
      amber: string;
      cascadeReady: string;
    };
    matrix: {
      legend: string;
      axis: string;
      likelihood: {
        rare: string;
        unlikely: string;
        possible: string;
        likely: string;
        almostCertain: string;
      };
      impact: {
        insignificant: string;
        minor: string;
        moderate: string;
        major: string;
        critical: string;
      };
    };
    categories: {
      financial: string;
      people: string;
      technology: string;
      market: string;
      operational: string;
      compliance: string;
    };
    cascadeEmpty: string;
    cascade: {
      title: string;
      subtitle: string;
      disclaimer: string;
      assumptionNote: string;
      assumed: string;
      triggers: {
        heading: string;
        cash_crisis: { label: string; desc: string };
        revenue_drop: { label: string; desc: string };
        key_person_loss: { label: string; desc: string };
        cyber_incident: { label: string; desc: string };
        custom: { label: string; desc: string };
      };
      severity: {
        heading: string;
        low: string;
        medium: string;
        high: string;
        critical: string;
      };
      context: {
        heading: string;
        hint: string;
        burnRate: string;
        revenue: string;
        runway: string;
        headcount: string;
      };
      customDesc: {
        label: string;
        placeholder: string;
      };
      run: string;
      running: string;
      errorPrefix: string;
      errorFallback: string;
      empty: {
        heading: string;
        body: string;
      };
      loading: {
        heading: string;
        body: string;
      };
      result: {
        idLabel: string;
        riskLevel: string;
        recovery: string;
        priorities: string;
        sequence: string;
        domainHeading: string;
        impactScoreAria: string;
        timeToImpact: string;
      };
      card: {
        show: string;
        hide: string;
        secondary: string;
        actions: string;
      };
    };
  };
  simulation: {
    title: string;
    subtitle: string;
    goldenPath: string;
    tip: {
      label: string;
      body: string;
    };
    tabs: {
      cascade: { label: string; desc: string };
      counterfactual: { label: string; desc: string };
      nl: { label: string; desc: string };
    };
    actionResult: { noAssumption: string; noAssumptionHelp: string; inFinance: string };
  };
  iliskiliTaraf: {
    title: string;
    subtitle: string;
    loading: string;
    relationships: {
      ortak: string;
      yonetici: string;
      aile: string;
      istirak: string;
      anaOrtaklik: string;
      kilitPersonel: string;
      diger: string;
    };
    matchedOn: {
      taxId: string;
      exactName: string;
      nameInText: string;
    };
    errors: {
      load: string;
      add: string;
      remove: string;
    };
    suggestions: {
      heading: string;
      body: string;
      row: string;
      addAria: string;
      add: string;
    };
    check: {
      heading: string;
      body: string;
      placeholder: string;
      try: string;
      matched: string;
      basis: string;
      basisNote: string;
      noMatch: string;
      registryEmpty: string;
    };
    register: {
      heading: string;
      count: string;
      namePlaceholder: string;
      relationshipAria: string;
      add: string;
      empty: string;
      matchKey: string;
      taxId: string;
      removeAria: string;
      remove: string;
      footnote: string;
    };
  };
  trVertical: {
    journalCheckFailed: string;
    title: string;
    subtitle: string;
    jobLabel: string;
    noJobs: string;
    companyPlaceholder: string;
    start: string;
    running: string;
    unknownError: string;
    reconciliation: string;
    ungrounded: string;
    stages: {
      ingest: string;
      cfo: string;
      accounting: string;
      boardDeck: string;
      done: string;
    };
    approval: {
      autoOk: string;
      autoOkBody: string;
      waiting: string;
      queueLink: string;
    };
    pnl: {
      summary: string;
      revenue: string;
      grossProfit: string;
      ebitda: string;
      netProfit: string;
      transactions: string;
      marginLine: string;
    };
    deck: {
      ready: string;
      size: string;
      download: string;
      downloadError: string;
    };
    accounting: {
      title: string;
      transactions: string;
      journalEntries: string;
      pendingApproval: string;
      balance: string;
      balanced: string;
      unbalanced: string;
    };
  };
  sizeProfile: {
    title: string;
    reason: string;
    safety: string;
    skip: string;
    next: string;
    questions: { outflow: string; headcount: string; inhouse: string };
    yes: string;
    no: string;
    profiles: { micro: string; small: string; medium: string };
    suggestion: {
      title: string;
      byVolume: string;
      byHeadcount: string;
      disagreement: string;
      other: string;
      confirm: string;
    };
    summary: { current: string; edit: string };
    menu: { simplified: string; undo: string; restored: string };
    saved: string;
    error: string;
  };
  scale: {
    materiality: {
      title: string;
      intro: string;
      current: string;
      fixedNote: string;
      basis: string;
      proposalTitle: string;
      proposalHint: string;
      acknowledge: string;
      own: string;
      ownLabel: string;
      amountFormat: string;
      reasonLabel: string;
      loading: string;
      loadFailed: string;
      ownerOnly: string;
      bounds: string;
      historyTitle: string;
      historyLine: string;
      historyReason: string;
      save: string;
      cancel: string;
      saved: string;
      stale: string;
      error: string;
      safety: string;
    };
    recipients: {
      title: string;
      toSmmm: string;
      hint: string;
      suggested: string;
      noSmmm: string;
      saved: string;
      error: string;
    };
    workload: {
      title: string;
      subtitle: string;
      empty: string;
      onay: string;
      close: string;
      briefing: string;
      switch: string;
      nothing: string;
      total: string;
      failed: string;
    };
    selfDecision: {
      confirmApprove: string;
      note: string;
      blockedTitle: string;
      waitingOther: string;
      thresholdMoved: string;
    };
  };
  baslangic: {
    title: string;
    subtitle: string;
    loadErrorTitle: string;
    loadErrorFallback: string;
    retry: string;
    progress: {
      complete: string;
      completeWaiting: string;
      count: string;
      aria: string;
    };
    steps: {
      company: { title: string; body: string };
      data: {
        title: string;
        body: string;
        cta: string;
        parasutConnected: string;
        uploaded: string;
      };
      analysis: { title: string; body: string; done: string };
      radar: {
        title: string;
        body: string;
        cta: string;
        waiting: string;
        loading: string;
        loadError: string;
        unknownTitle: string;
        unknownBody: string;
        known: string;
      };
      auto: {
        title: string;
        body: string;
        cta: string;
        emailOn: string;
        parasutAuto: string;
      };
    };
    optionalBadge: string;
    calculating: {
      title: string;
      body: string;
    };
    ready: {
      title: string;
      body: string;
      toRadar: string;
      toLogbook: string;
      waitingTitle: string;
      waitingBody: string;
      toApprovals: string;
    };
    status: { done: string; todo: string };
    form: {
      nameLabel: string;
      namePlaceholder: string;
      save: string;
      createError: string;
    };
    analysis: {
      startingSoon: string;
      connectFirst: string;
      approvalTitle: string;
      confidenceLow: string;
      confidenceWith: string;
      viewResults: string;
      approveAndFinish: string;
      confirmTitle: string;
      confirmBody: string;
      cancel: string;
      approve: string;
      approveError: string;
      failedTitle: string;
      noReason: string;
      reconnect: string;
      processing: string;
    };
  };
  kurumsallasma: {
    title: string;
    subtitle: string;
    recompute: string;
    loadError: string;
    recomputeError: string;
    gradeLabel: string;
    trend: string;
    measurements: string;
    dimensions: string;
    weightLine: string;
    recommendations: string;
  };
  pilot: {
    notOperatorTitle: string;
    notOperatorBody: string;
    notOperatorLink: string;
    title: string;
    subtitle: string;
    refresh: string;
    loadError: string;
    genericError: string;
    noData: string;
    npsOutOf: string;
    stats: {
      totalUsers: string;
      maxUsers: string;
      freeSlots: string;
      pendingInvites: string;
      usedInvites: string;
    };
    feedback: {
      summary: string;
      npsScore: string;
      promoters: string;
      passives: string;
      detractors: string;
      analysisQuality: string;
      accuracy: string;
      usefulness: string;
      topBenefits: string;
      topGaps: string;
    };
    generate: {
      heading: string;
      emailLabel: string;
      emailPlaceholder: string;
      companyLabel: string;
      companyPlaceholder: string;
      noteLabel: string;
      notePlaceholder: string;
      submit: string;
      sent: string;
    };
    invites: {
      heading: string;
      used: string;
      expired: string;
      legacy: string;
      copyLink: string;
      revoke: string;
    };
    recent: {
      heading: string;
      npsBadge: string;
    };
    empty: {
      heading: string;
      body: string;
    };
    radarBacktest: {
      heading: string;
      subheading: string;
      projected: string;
      actual: string;
      variance: string;
      variancePct: string;
      accuracyTier: string;
      noActual: string;
      noForecastSnapshot: string;
      tierHigh: string;
      tierModerate: string;
      tierLow: string;
      tierNoActual: string;
      tierNoForecastSnapshot: string;
      tierZeroActual: string;
    };
    decisionMetrics: {
      heading: string;
      subheading: string;
      answered: string;
      answeringCompanies: string;
      adoptionRate: string;
      dismissalRate: string;
      adopted: string;
      deferred: string;
      dismissed: string;
    };
  };
  settingsAlerts: {
    title: string;
    subtitle: string;
    enable: string;
    enableHint: string;
    slackLabel: string;
    slackPlaceholder: string;
    emailLabel: string;
    emailPlaceholder: string;
    save: string;
    saving: string;
    saved: string;
    savedLocal: string;
    saveFailed: string;
  };
  settingsWorkspace: {
    title: string;
    subtitle: string;
    advanced: string;
    loading: string;
    createWorkspace: string;
    planBadge: string;
    planUnknown: string;
    memberCount: string;
    roles: {
      owner: string;
      admin: string;
      cfo: string;
      analyst: string;
      viewer: string;
      smmm: string;
    };
    errors: {
      noWorkspace: string;
      loadFailed: string;
      generic: string;
      inviteFailed: string;
    };
    locale: {
      title: string;
      subtitle: string;
      localeLabel: string;
      currencyLabel: string;
      countryLabel: string;
      trPackTitle: string;
      trPackBody: string;
      focusTitle: string;
      focusBody: string;
      save: string;
      saved: string;
      saveFailed: string;
    };
    localeOptions: {
      "en-US": string;
      "en-GB": string;
      "tr-TR": string;
      "de-DE": string;
    };
    countries: {
      US: string;
      GB: string;
      TR: string;
      DE: string;
      AE: string;
      SG: string;
    };
    semantic: {
      title: string;
      subtitle: string;
      rebuild: string;
      rebuilt: string;
      rebuildFailed: string;
    };
    alerts: {
      loading: string;
      title: string;
      slack: {
        title: string;
        body: string;
        howto: string;
        webhookLabel: string;
        webhookPlaceholder: string;
        channelLabel: string;
        channelPlaceholder: string;
        test: string;
        testSent: string;
        testFailed: string;
      };
      email: {
        label: string;
        placeholder: string;
        hint: string;
      };
      severity: {
        label: string;
        info: string;
        warning: string;
        critical: string;
        hint: string;
      };
      digest: {
        title: string;
        body: string;
      };
      save: string;
      saved: string;
      saveFailed: string;
    };
    members: {
      title: string;
      empty: string;
      removeAria: string;
    };
    invite: {
      title: string;
      placeholder: string;
      button: string;
      hint: string;
      roleLabel: string;
      sent: string;
      notSent: string;
    };
    pendingInvites: {
      title: string;
      expiresAt: string;
      copyAria: string;
      cancelAria: string;
    };
    roleDescriptions: Record<"owner" | "admin" | "cfo" | "smmm" | "analyst" | "viewer", string>;
  };
  tetikler: {
    title: string;
    subtitle: string;
    refresh: string;
    loading: string;
    newRule: string;
    editRule: string;
    formName: string;
    formNamePlaceholder: string;
    formEvents: string;
    eventKinds: {
      jobCompleted: { label: string; hint: string };
      txArrived: { label: string; hint: string };
      anomalyDetected: { label: string; hint: string };
      schedule: { label: string; hint: string };
    };
    formCondition: string;
    formConditionPlaceholder: string;
    simpleEditor: string;
    jsonEditor: string;
    formAction: string;
    formCooldown: string;
    formParams: string;
    formParamsPlaceholder: string;
    formEnabled: string;
    submitCreate: string;
    submitSaving: string;
    submitUpdate: string;
    cancel: string;
    dryRunTitle: string;
    dryRunSubtitle: string;
    dryRunCondition: string;
    dryRunConditionPlaceholder: string;
    dryRunValues: string;
    dryRunButton: string;
    dryRunBusy: string;
    dryRunYes: string;
    dryRunNo: string;
    dryRunUnknownMetrics: string;
    dryRunLoadAria: string;
    rulesHeading: string;
    rulesHeadingNoCount: string;
    rulesEmpty: string;
    colName: string;
    colEvents: string;
    colAction: string;
    colCooldown: string;
    colEnabled: string;
    colLog: string;
    cooldownUnit: string;
    toggleEnable: string;
    toggleDisable: string;
    editAria: string;
    deleteAria: string;
    logAria: string;
    logFiltered: string;
    logClearFilter: string;
    logHeading: string;
    logFilteredHeading: string;
    logEmpty: string;
    colTime: string;
    colRule: string;
    colEvent: string;
    colStatus: string;
    colDetail: string;
    statusFired: string;
    statusCooldown: string;
    statusConditionFalse: string;
    statusDuplicate: string;
    statusError: string;
    catalogHint: string;
    errNameRequired: string;
    errEventsRequired: string;
    errConditionJson: string;
    errParamsJson: string;
    errValuesJson: string;
    errGeneric: string;
    confirmDelete: string;
    updated: string;
    created: string;
    deleted: string;
  };
  /** Brand landing (`/`). Design source: DESIGN.md → Brand layer. */
  brandLanding: {
    skip: string;
    homeLabel: string;
    navLabel: string;
    nav: { product: string; how: string; trust: string; faq: string; login: string };
    hero: {
      eyebrow: string;
      titleBefore: string;
      titleEm: string;
      titleAfter: string;
      tagline: string;
      lead: string;
      primary: string;
      primaryOpen: string;
      secondary: string;
      sources: string[];
      sceneLabel: string;
    };
    product: { eyebrow: string; title: string; lead: string; tablistLabel: string; sample: string };
    tabs: Record<
      "hafta" | "eksik" | "musteri" | "ozet",
      { label: string; path: string; title: string; body: string; bullets: string[] }
    >;
    panels: {
      week: {
        date: string;
        payTitle: string;
        pay: { name: string; due: string; amount: string }[];
        collectTitle: string;
        collect: { name: string; due: string; amount: string }[];
        otherCurrency: { name: string; due: string; amount: string; note: string };
        leftOutTitle: string;
        leftOut: string;
      };
      missing: { title: string; rows: { what: string; why: string }[]; actions: string[]; note: string };
      customer: {
        title: string; overdue: string; marks: string[]; promise: string; draftTitle: string; draft: string;
        missingTitle: string; missingItems: string[]; notSent: string;
      };
      summary: {
        paper: string; hideNames: string; lines: { k: string; v: string }[];
        unknownsTitle: string; unknowns: string[]; archive: string; file: string;
      };
    };
    how: { eyebrow: string; title: string };
    steps: { n: string; title: string; body: string }[];
    trust: { titleBefore: string; titleEm: string; titleAfter: string };
    pillars: { title: string; body: string }[];
    faq: { title: string; items: { q: string; a: string }[] };
    close: { title: string; note: string; noteOpen: string; cta: string; ctaOpen: string; demo: string };
    footer: { sample: string };
  };
  // Amounts in other currencies are never added to the base total (no exchange-rate source).
  figureParts: {
    incomeCash: string;
    incomeOpen: string;
    expenseCash: string;
    expenseOpen: string;
    book: string;
    unknown: string;
    twice: string;
    proposedIncome: string;
    proposedExpense: string;
  };
  otherCurrency: {
    notConverted: string;
    revenueOf: string;
    expenseOf: string;
    inOf: string;
    outOf: string;
    ratiosNote: string;
    assumed: string;
    unconfirmed: string;
    chooseTitle: string;
    chooseBody: string;
    chooseBodyShown: string;
    confirmLink: string;
    confirmByOwner: string;
    leftOut: string;
    perCurrency: string;
    unknown: string;
    dominantCaption: string;
    journalLeftOut: string;
  };
  heldRows: {
    title: string;
    subtitle: string;
    empty: string;
    failed: string;
    actionFailed: string;
    linkWaiting: string;
    figuresIncomplete: string;
    linkJob: string;
    from: string;
    release: string;
    openingIsDeposit: string;
    openingIsWithdrawal: string;
    openingIsMovement: string;
    openingIsBalance: string;
    openingLooks: string;
    summaryLooks: string;
    summaryIsTotal: string;
    summaryEvidence: { name: string; adjacent: string; same_direction: string; net: string };
    correct: string;
    reject: string;
    save: string;
    cancel: string;
    releaseGroup: string;
    blocked: string;
    direction: string;
    income: string;
    expense: string;
    currency: string;
    date: string;
    amount: string;
    amountExample: string;
    amountInvalid: string;
    unknownAmount: string;
    unknownDate: string;
    unknownDirection: string;
    unknownCurrency: string;
    currencyTitle: string;
    currencyBody: string;
    fileCurrency: {
      title: string;
      body: string;
      bodyMentioned: string;
      noCompanyChange: string;
      companyOffer: string;
      companyOfferHint: string;
      yes: string;
      other: string;
      otherLabel: string;
      otherYes: string;
      pickTitle: string;
      mixed: string;
      failed: string;
    };
    currencyGroups: {
      intro: string;
      groupTitle: string;
      groupTitleNamed: string;
      meta: string;
      metaNoDates: string;
      codePlaceholder: string;
      firstRows: string;
      chooseLabel: string;
      choosePlaceholder: string;
      otherOption: string;
      otherLabel: string;
      yes: string;
      separate: string;
      wholeFile: string;
      wholeYes: string;
      notChecked: string;
      cannotNow: string;
      done: string;
      recordedWaiting: string;
      recordedOther: string;
      undo: string;
      undone: string;
      failed: string;
      undoFailed: string;
    };
    currencyConfirm: string;
    currencyConfirmed: string;
    reasons: Record<string, string>;
    fileTitle: string;
    fileBodyNoSignal: string;
    fileBodyBalance: string;
    fileBodyConvention: string;
    fileBodyInconclusive: string;
    fileConventionQuestion: string;
    openTitle: string;
    openQuestionColumn: string;
    openQuestionValue: string;
    openQuestionPlain: string;
    openQuestionAll: string;
    openBody: string;
    openExampleColumn: string;
    openExampleValue: string;
    openAsRead: string;
    openAsReadBoth: string;
    openInverted: string;
    openInvertedBoth: string;
    openAllIn: string;
    openAllOut: string;
    openReceivable: string;
    openPayable: string;
    openSignQuestion: string;
    openSignReading: string;
    openSignBody: string;
    openSignBodyUniform: string;
    openSignOptions: { sign_correct: string; sign_inverted: string; only_income: string; only_expense: string };
    openNotRemembered: string;
    fileConventionMapping: string;
    fileRememberDenied: string;
    fileBodySign: string;
    fileNoAccount: string;
    fileRows: string;
    fileColumns: string;
    fileSamples: string;
    fileRemember: string;
    fileRoles: Record<string, string>;
    fileOptions: Record<string, string>;
    mappingsTitle: string;
    mappingUnnamed: string;
    mappingsBody: string;
    mappingsEmpty: string;
    mappingsFailed: string;
    mappingsLoading: string;
    mappingsLink: string;
    mappingRevoke: string;
    assumedCurrency: string;
    ingestRead: string;
    ingestReadAdded: string;
    ingestReadAdding: string;
    ingestReadApproval: string;
    ingestWhereApprove: string;
    ingestDuplicatesWaiting: string;
    ingestEarlierSetAside: string;
    ingestEarlierKept: string;
    ingestAlready: string;
    ingestCurrencyAssumed: string; // {code} {count}
    ingestTransfers: string;
    ingestSkippedTitle: string;
    ingestLost: string;
    ingestFallback: string;
    ingestBalanceVerified: string;
    ingestBalancePartial: string;
    ingestBalanceUnverified: string;
    ingestPagesTitle: string;
    ingestPagesHeld: string;
    fileSignQuestion: string;
    fileSignReading: string;
    fileBodySignUniform: string;
    ingestOutsideChain: string;
    filePreviousAnswer: string;
    fileConfirm: string;
    fileStanding: string;
    mappingStanding: string;
    mappingFlagged: string;
    fileSuggested: string;
  };
  settlementNotice: {
    assumedTitle: string;
    assumedBody: string;
    assumedRow: string;
    kindReceivable: string;
    kindPayable: string;
    bankLine: string;
    basisInvoiceNumber: string;
    basisCounterparty: string;
    undo: string;
    undone: string;
    undoFailed: string;
    matchedTitle: string;
    matchedRow: string;
    matchedLink: string;
  };
  inviteLink: {
    createdNotSent: string;
    passItOn: string;
    copy: string;
    copied: string;
    copyFailed: string;
    linkLabel: string;
  };
  inviteOnly: {
    title: string;
    body: string;
    contact: string;
    noContact: string;
    signIn: string;
  };
  pilotInvite: {
    title: string;
    loading: string;
    loadFailed: string;
    invitedTo: string;
    forAddress: string;
    addressFromInvite: string;
    fullName: string;
    password: string;
    passwordHint: string;
    submit: string;
    submitting: string;
    failed: string;
    unknownTitle: string;
    unknownBody: string;
    expiredTitle: string;
    expiredBody: string;
    usedTitle: string;
    usedBody: string;
    closedBody: string;
    signIn: string;
  };
  acceptInvite: {
    title: string;
    loading: string;
    loadFailed: string;
    invitedTo: string;
    forAddress: string;
    states: {
      unknownTitle: string;
      unknownBody: string;
      expiredTitle: string;
      expiredBody: string;
      usedTitle: string;
      usedBody: string;
      signIn: string;
    };
    wrongAccount: { title: string; body: string; signOut: string };
    existing: { lead: string };
    created: { lead: string; fullName: string };
    signedIn: { lead: string };
    password: string;
    passwordHint: string;
    join: string;
    joinCreate: string;
    joining: string;
    wrongPassword: string;
    failed: string;
    switching: string;
  },
  heldAnalysis: {
    title: string;
    titleFollowing: string;
    followingNote: string;
    hint: string;
    approve: string;
    reject: string;
    rejectReason: string;
    viewResults: string;
    confirmTitle: string;
    confirmBody: string;
    confirmRejectTitle: string;
    confirmRejectBody: string;
    confirmApprove: string;
    confirmReject: string;
    cancel: string;
    approved: string;
    rejected: string;
    actionFailed: string;
    balanceProven: string;
    balanceFuture: string;
    confirmBalanceNote: string;
    confirmBalanceNoteRows: string;
    alreadyDecided: string;
    reasons: {
      rowsAll: string;
      rowsResolved: string;
      rows: string;
      confidence: string;
      weakest: string;
      weakestNoPct: string;
      step: string;
      noRows: string;
      unspecified: string;
    };
    steps: {
      data_ingestion: string;
      pnl: string;
      cashflow: string;
      forecast: string;
      anomaly: string;
      multi_period: string;
      tax: string;
      budget: string;
      reconciliation: string;
      reflection: string;
      unknown: string;
    };
    unreadable: {
      title: string;
      noDateAmount: string;
      noRows: string;
      noTransactions: string;
      generic: string;
      headersFound: string;
      expected: string;
      whatNext: string;
      noHeaders: string;
    };
    queues: {
      title: string;
      none: string;
      analyses: string;
      rows: string;
      duplicates: string;
      settlements: string;
      plans: string;
      agents: string;
      rowsTitle: string;
      rowsHint: string;
      openRows: string;
      badge: string;
      rowsCurrency: string;
      rowsOther: string;
      rowsCurrencyHint: string;
    };
    setup: {
      waitingTitle: string;
      waitingBody: string;
      waitingUnknownTitle: string;
      waitingUnknownBody: string;
      waitingCta: string;
      running: string;
      analysesRunning: string;
      analysesHeld: string;
      analysesFollowing: string;
      analysesDone: string;
    };
    pnl: {
      runningTitle: string;
      runningBody: string;
      heldTitle: string;
      heldBody: string;
      heldCta: string;
      failedTitle: string;
      noReason: string;
    };
  };
  jobState: {
    failedBody: string;
    retry: string;
    retrying: string;
    retryFailed: string;
    uploadOther: string;
    slowTitle: string;
    slowBody: string;
    slowHint: string;
  };
  globalError: {
    title: string;
    body: string;
    retry: string;
    ref: string;
  };
  transactionsPage: {
    title: string;
    count: string;
    countFiltered: string;
    partialList: string;
    partialListOldTotals: string;
    editHint: string;
    totalIn: string;
    totalOut: string;
    net: string;
    exportCsv: string;
    exportAria: string;
    searchPlaceholder: string;
    searchAria: string;
    filterTypeAria: string;
    allTypes: string;
    income: string;
    expense: string;
    filterCategoryAria: string;
    allCategories: string;
    clear: string;
    clearAria: string;
    listAria: string;
    colDate: string;
    colDescription: string;
    colVendor: string;
    colCategory: string;
    colAmount: string;
    sortBy: string;
    estimated: string;
    estimatedTitle: string;
    kdvTitle: string;
    stopajTitle: string;
    assumed: string;
    assumedTitle: string;
    noMatch: string;
    showing: string;
    prev: string;
    next: string;
    page: string;
    emptyTitle: string;
    emptyBody: string;
    emptyCta: string;
    applyToVendor: string;
  };
  decisionLog: {
    title: string;
    subtitle: string;
    empty: string;
    failed: string;
    forbidden: string;
    loading: string;
    filterKind: string;
    filterWho: string;
    filterFrom: string;
    filterTo: string;
    allKinds: string;
    everyone: string;
    clear: string;
    colWhen: string;
    colWho: string;
    colKind: string;
    colOutcome: string;
    viaHuman: string;
    viaRule: string;
    viaSystem: string;
    ruleNote: string;
    unknownPerson: string;
    unknownKind: string;
    unknownOutcome: string;
    historyTitle: string;
    historyEmpty: string;
    historyFailed: string;
    historyForbidden: string;
    historyOpen: string;
    historyShowing: string;
    showAll: string;
    detail: string;
    before: string;
    after: string;
    evidence: string;
    reason: string;
    replaces: string;
    replacedBy: string;
    prev: string;
    next: string;
    page: string;
    kinds: Record<string, string>;
    outcomes: Record<string, string>;
    history: {
      digestTitle: string;
      digestTotal: string;
      digestKnown: string;
      digestByKind: string;
      digestAmounts: string;
      digestNoAmounts: string;
      digestEmpty: string;
      digestTruncated: string;
      notAMeasure: string;
      directionReceivable: string;
      directionPayable: string;
      monthLabel: string;
      search: string;
      searchPlaceholder: string;
      filterCurrency: string;
      allCurrencies: string;
      filterState: string;
      stateAny: string;
      stateKnown: string;
      stateUndetermined: string;
      exportLabel: string;
      exportFailed: string;
      colSubject: string;
      colDecision: string;
      colShown: string;
      colQuestion: string;
      undo: string;
      undoHint: string;
      undoFailed: string;
      colAnswer: string;
      colLater: string;
      shownNone: string;
      changeRecorded: string;
      changeWas: string;
      subjectNone: string;
      amountNone: string;
      badgeKnown: string;
      badgeUndetermined: string;
      badgeNotTracked: string;
      open: string;
      drawerTitle: string;
      drawerFailed: string;
      drawerLoading: string;
      changeLabel: string;
      chainTitle: string;
      chainCurrent: string;
      laterTitle: string;
      laterNote: string;
      laterNone: string;
      laterNotTracked: string;
      promisedOn: string;
      newDate: string;
      laterCount: string;
      truncated: string;
      emptyAll: string;
      weekOf: string;
      who: string;
    };
    facts: Record<string, string>;
  };
  decisionOutcome: {
    title: string;
    subtitle: string;
    loading: string;
    empty: string;
    failed: string;
    retry: string;
    more: string;
    proposed: string;
    recordedOn: string;
    weekOf: string;
    shownText: string;
    statementLabel: string;
    statementLine: string;
    statementNote: string;
    expectedActual: string;
    responses: { done: string; deferred: string; dismissed: string };
    line: {
      confirmed: string;
      confirmedNoDate: string;
      partial: string;
      partialOn: string;
      notYet: string;
      unknownCurrency: string;
    };
    overdue: string;
    beforeResponse: string;
    unknown: { noItems: string; itemsMissing: string; generic: string };
    missingItems: string;
    deferral: { paidOnOrAfter: string; paidBefore: string; notYet: string; unknown: string; originalDue: string };
  };
  codes: {
    unknown: string;
    category: {
      revenue: string;
      cogs: string;
      salary: string;
      rent: string;
      utilities: string;
      marketing: string;
      technology: string;
      tax: string;
      loan: string;
      other_expense: string;
      other_income: string;
      tax_payment: string;
      transfer: string;
    };
    role: {
      owner: string;
      admin: string;
      cfo: string;
      analyst: string;
      viewer: string;
      smmm: string;
    };
    jobStatus: {
      pending: string;
      ingesting: string;
      analyzing: string;
      awaiting_review: string;
      completed: string;
      failed: string;
      running: string;
      queued: string;
    };
    health: {
      excellent: string;
      good: string;
      warning: string;
      critical: string;
    };
    severity: {
      critical: string;
      high: string;
      medium: string;
      low: string;
      warning: string;
      info: string;
    };
    integrationStatus: {
      pending: string;
      active: string;
      error: string;
      disconnected: string;
      expired: string;
      firma_secimi: string;
    };
    syncStatus: {
      success: string;
      error: string;
      partial: string;
      running: string;
    };
    conflictStatus: {
      open: string;
      resolved: string;
      dismissed: string;
      escalated: string;
    };
    resolution: {
      pending: string;
      open: string;
      approved: string;
      rejected: string;
      resolved: string;
      dismissed: string;
      acknowledged: string;
    };
  };
  categoryEditor: {
    listLabel: string;
    triggerLabel: string;
    updated: string;
    updateFailed: string;
    savedAsRule: string;
  };
  scanToast: {
    complete: string;
    critical: string;
    failed: string;
    dismiss: string;
  };
  entry: {
    sessionExpired: string;
    loading: string;
    continue: string;
  };
  ccLeftovers: {
    crossTitle: string;
    crossCount: string;
    crossEmptyTitle: string;
    crossEmptyBody: string;
    metrics: Record<string, string>;
  };
  ccPage: {
    companyHealth: string;
    nineAgentAvg: string;
    semanticBrief: string;
    owner: string;
    managementLayer: string;
    checking: string;
    escalationActive: string;
    slaBreachDetected: string;
    recentFailuresReview: string;
    openConflicts: string;
    generateDeck: string;
    completedJobs: string;
    failedJobs: string;
    awaitingReview: string;
    queueDepth: string;
    notAvailable: string;
    slaP95: string;
    completion: string;
    firstResult: string;
    slaBreaches: string;
    noSlaBreaches: string;
    breachLine: string;
    recentFailures: string;
    noRecentFailures: string;
    unknownError: string;
    suggestedActions: string;
    autoChain: string;
    cfoAutoChain: string;
    agentsCompletedAria: string;
    loadingAria: string;
    analysisFailed: string;
    loadFailedBody: string;
    retry: string;
    heading: string;
    agentsCount: string;
    liveSync: string;
    refreshAria: string;
    refreshing: string;
    refresh: string;
    noDataTitle: string;
    noDataBody: string;
    noDataUpload: string;
    noDataGuide: string;
    agentsNeedAttention: string;
    highRisks: string;
    agentHealthStatus: string;
    hideDetails: string;
    showAgentHealth: string;
    agentsTracked: string;
    crossDomainRisks: string;
    quickWins: string;
    lastUpdated: string;
    footerHint: string;
    ceoSynthesisNode: string;
  };
  codesAgent: {
    CFO: string;
    CEO: string;
    CTO: string;
    CMO: string;
    COO: string;
    CHRO: string;
    Compliance: string;
    Risk: string;
    "Internal Audit": string;
    Audit: string;
  };
  shell: {
    userMenu: string;
    workspaceSettings: string;
    billing: string;
    signOut: string;
    criticalAnomalies: string;
    homeAria: string;
    mainNav: string;
    recentAnalyses: string;
    unreadableTag: string;
    upgradePlan: string;
    upgradeHint: string;
    planChip: string;
    breadcrumb: string;
    sidebarNav: string;
    mobileNav: string;
    closeMenu: string;
    openMenu: string;
    printedOn: string;
  };
  feedback: {
    open: string;
    title: string;
    subtitle: string;
    close: string;
    ratingAnalysis: string;
    ratingAccuracy: string;
    ratingUsefulness: string;
    ratingSpeed: string;
    starAria: string;
    npsQuestion: string;
    npsAria: string;
    npsLow: string;
    npsHigh: string;
    commentPlaceholder: string;
    gapPlaceholder: string;
    needInput: string;
    submit: string;
    sending: string;
    later: string;
    successTitle: string;
    successBody: string;
    errorGeneric: string;
    errorSession: string;
    errorInvalid: string;
    errorSummary: string;
    errorReport: string;
    errorReportHint: string;
  };
  billingSuccess: {
    titlePaid: string;
    bodyPaid: string;
    titleNone: string;
    bodyNone: string;
    titleUnknown: string;
    bodyUnknown: string;
    back: string;
    open: string;
    popular: string;
  };
  conflicts: {
    title: string;
    openCount: string;
    run: string;
    loading: string;
    unavailable: string;
    none: string;
    versus: string;
    resolve: string;
    reconcile: string;
    ledgerSource: string;
    topics: {
      cash_risk: string;
      revenue_outlook: string;
      revenue_vs_canonical_inflow: string;
      growth_vs_cash: string;
    };
  };
  boardDeck: {
    title: string;
    slide: string;
    previous: string;
    next: string;
    navigation: string;
    goTo: string;
  };
  pipelineGraph: {
    close: string;
    group: string;
    status: string;
    confidence: string;
    duration: string;
    graphAria: string;
    statuses: {
      pending: string;
      running: string;
      success: string;
      error: string;
      completed: string;
      failed: string;
    };
  };
  evidenceUi: {
    noEvidence: string;
    tx: string;
    semantic: string;
    disclaimer: string;
    metricsTitle: string;
    metricOther: string;
    yes: string;
    no: string;
    metricNames: Record<string, string>;
    period: string;
    decisionBrief: string;
    baselinePrefix: string;
    baselineTitle: string;
    baselineSources: {
      semantic: string;
      context: string;
      job: string;
      none: string;
    };
  };
  systemStatus: {
    online: string;
    offline: string;
    checking: string;
    active: string;
    title: string;
    apiDocs: string;
    apiDocsAria: string;
    backend: string;
    activeAnalyses: string;
    completedToday: string;
    refreshNote: string;
  };
  sweepMisc: {
    trendingUp: string;
    trendingDown: string;
    stable: string;
    busFactor: string;
    median: string;
    aiChat: string;
    aiPipeline: string;
    companyPlaceholder: string;
  };
  passwordReset: {
    forgot: {
      title: string;
      lead: string;
      email: string;
      submit: string;
      submitting: string;
      sentTitle: string;
      sentBody: string;
      tooMany: string;
      failed: string;
      back: string;
    };
    reset: {
      title: string;
      lead: string;
      newPassword: string;
      passwordHint: string;
      confirm: string;
      mismatch: string;
      submit: string;
      submitting: string;
      successTitle: string;
      successBody: string;
      signIn: string;
      invalidTitle: string;
      invalidBody: string;
      expiredTitle: string;
      expiredBody: string;
      usedTitle: string;
      usedBody: string;
      requestNew: string;
      tooMany: string;
      failed: string;
    };
  };
  firstRun: {
    registerSteps: {
      termsNotPublished: string;
      account: string;
      company: string;
      companyTitle: string;
      companyNameLabel: string;
      fullNamePlaceholder: string;
      companyNamePlaceholder: string;
      companyHint: string;
      createCompany: string;
    };
    registerErrors: {
      emailInvalid: string;
      emailTaken: string;
      passwordShort: string;
      passwordRejected: string;
      nameInvalid: string;
      general: string;
      unreachable: string;
      fixBelow: string;
    };
    companyName: {
      carried: string;
    };
    currency: {
      title: string;
      body: string;
      label: string;
      placeholder: string;
      confirm: string;
      saving: string;
      confirmed: string;
      failed: string;
      ownerOnly: string;
    };
    uploadAllowance: {
      left: string;
      none: string;
      renews: string;
      askInviter: string;
      askContact: string;
      noneShort: string;
      unreadable: string;
    };
    emptyPages: {
      openLatest: string;
      noResultTitle: string;
      noResultBody: string;
      noResultCta: string;
    };
  };
  emailVerification: {
    title: string;
    verifying: string;
    successTitle: string;
    successBody: string;
    signIn: string;
    invalidTitle: string;
    invalidBody: string;
    expiredTitle: string;
    expiredBody: string;
    usedTitle: string;
    usedBody: string;
    failedTitle: string;
    failed: string;
    resendLead: string;
    email: string;
    resend: string;
    sending: string;
    sentTitle: string;
    sentBody: string;
    tooMany: string;
    registered: { title: string; body: string; resend: string };
    notSent: { title: string; body: string; recorded: string; noLink: string };
    unverified: { body: string; resend: string };
  };
  /** The "not found" screen, also what a switched-off legacy dashboard answers with. */
  ipAllowList: {
    title: string; intro: string; readOnly: string; loading: string; loadFailed: string; forbidden: string;
    stateOn: string; stateOff: string; callerIp: string; callerUnknown: string; listTitle: string; listEmpty: string;
    unsaved: string; toggleLabel: string; addLabel: string; addPlaceholder: string; add: string; addMine: string;
    remove: string; removeLabel: string; needEntry: string; save: string; saving: string; saved: string;
    saveFailed: string; revert: string; refusedTitle: string;
    errors: { invalid: string; catchAll: string; mapped: string; duplicate: string; tooMany: string };
    lockout: { title: string; intro: string; hint: string; confirm: string; cancel: string };
  };
  deliveryStatus: {
    title: string; intro: string; loading: string; loadFailed: string; forbidden: string; empty: string;
    channels: { slack: string; webhook: string };
    failing: string; working: string; lastSuccess: string; noSuccess: string; lastFailure: string; noFailure: string;
    reason: string; reasonFallback: string;
  };
  failedEmails: {
    title: string; intro: string; loading: string; loadFailed: string; forbidden: string; empty: string;
    failed: string; retrying: string; retryingAt: string; attempts: string; reason: string; reasonFallback: string;
    retry: string; retryFailed: string; queued: string;
  };
  liveRefusal: { title: string; generic: string; recovery: string };
  notFound: { title: string; body: string; home: string };
  /** The blocking prompt after sign-in while a current notice version is not accepted. */
  noticeGate: {
    title: string; intro: string; version: string; open: string; notPublished: string; consequence: string;
    accept: string; accepting: string; signOut: string; acceptFailed: string; stale: string;
    loading: string; loadFailed: string; retry: string;
    /** The text is not published and acceptance is closed on this host. */
    blocked: string;
    blockedTitle: string;
    blockedIntro: string;
    blockedNext: string;
  };
  /** Screens that would call a language model, where none runs (LLM_DATA_MODE=off): said, not failed. */
  aiOff: { title: string; body: string };
  /** Settings > Veri ve gizlilik: notices, own data, company export and erasure, third parties, retention. */
  settingsPrivacy: {
    title: string;
    subtitle: string;
    loading: string;
    loadFailed: string;
    notices: {
      title: string;
      intro: string;
      privacyNotice: string;
      terms: string;
      version: string;
      acceptedOn: string;
      mustAccept: string;
      accept: string;
      saving: string;
      noLink: string;
      openText: string;
    };
    mine: {
      title: string;
      intro: string;
      download: string;
      downloading: string;
      downloadFailed: string;
      deleteTitle: string;
      deleteIntro: string;
      emailLabel: string;
      deleteButton: string;
      working: string;
      scheduled: string;
      soleOwner: string;
      wrongEmail: string;
      failed: string;
    };
    company: {
      title: string;
      ownerOnly: string;
      exportTitle: string;
      exportIntro: string;
      exportRequest: string;
      exportWorking: string;
      exportReady: string;
      exportDownload: string;
      csvIntro: string;
      csvLedger: string;
      csvOpenItems: string;
      exportFailed: string;
      exportFailedRequest: string;
      eraseTitle: string;
      eraseIntro: string;
      eraseRequest: string;
      erasePhrase: string;
      eraseConfirm: string;
      eraseScheduled: string;
      eraseCancel: string;
      eraseFailed: string;
      pendingTitle: string;
      kindOrg: string;
      kindMember: string;
      states: {
        pending: string; scheduled: string; executing: string; cleanupPending: string; failed: string; blocked: string;
        contactWith: string; contactNone: string; reference: string;
      };
    };
    thirdParties: { title: string; intro: string; masked: string; maskedPartly: string; aiOff: string; aiOn: string; aiOnNoProvider: string; aiStatusLoading: string; notMasked: string; reaches: string; items: Record<string, { name: string; sends: string }> };
    /** "Yapay zekâya giden veri" (owner only): provider, mode, categories sent, 30-day counters. */
    aiEgress: {
      title: string; intro: string; provider: string; providerDefault: string; local: string; outside: string;
      current: string; sourceOrg: string; sourcePlatform: string; chooseTitle: string; capped: string; useDefault: string;
      saved: string; failed: string; notAllowed: string; categoriesTitle: string; documentNever: string; usageTitle: string; usage: string;
      usageNote: string; dictionary: string; dictionaryTruncated: string; dictionaryIncomplete: string; residual: string;
      refused: string; reindexPending: string;
      modes: Record<"off" | "masked" | "raw", { label: string; hint: string }>;
      categories: Record<string, string>;
      states: Record<"sent" | "replaced" | "partly" | "not_sent", string>;
    };
    retention: {
      title: string;
      intro: string;
      dryRunOn: string;
      dryRunOff: string;
      unit: string;
      keep: string;
      floor: string;
      platform: string;
      yours: string;
      save: string;
      saving: string;
      saved: string;
      failed: string;
      reset: string;
      labels: Record<string, string>;
    };
  };
  degisim: {
    title: string;
    subtitle: string;
    noPrevious: string;
    compared: string;
    showRecords: string;
    hideRecords: string;
    moreRecords: string;
    openList: string;
    total: string;
    none: string;
    missingThen: string;
    missingNow: string;
    noName: string;
    originWorld: string;
    originNewData: string;
    originUndetermined: string;
    originCountWorld: string;
    originCountNewData: string;
    originCountUndetermined: string;
    balanceTitle: string;
    balanceThen: string;
    balanceNow: string;
    balanceDiff: string;
    balanceFromStatement: string;
    balanceUndetermined: string;
    balanceStale: string;
    collectedTitle: string;
    collectedSummary: string;
    withPromise: string;
    overdueTitle: string;
    overdueReceivables: string;
    overduePayables: string;
    promisesTitle: string;
    promisesKept: string;
    promisesPassed: string;
    promisesNew: string;
    promisesNote: string;
    paidTitle: string;
    paidSummary: string;
    enteredTitle: string;
    enteredSummary: string;
    enteredWorld: string;
    newDataTitle: string;
    newDataFiles: string;
    newDataRows: string;
    newDataWaiting: string;
    newDataWaitingLink: string;
    newDataNote: string;
    decisionsTitle: string;
    decisionsSummary: string;
    decisionsLink: string;
    dueOn: string;
    promisedOn: string;
    paidOn: string;
    daysOverdue: string;
    stillOpen: string;
    rowsAdded: string;
    instrumentTax: string;
    instrumentCheque: string;
    instrumentNote: string;
    instrumentRecurring: string;
    fileStatus: string;
    nothingListed: string;
    onDate: string;
    failed: string;
  };
  customers: {
    title: string;
    listTitle: string;
    listSubtitle: string;
    loading: string;
    failed: string;
    retry: string;
    notFound: string;
    backToList: string;
    searchLabel: string;
    searchPlaceholder: string;
    sortLabel: string;
    sortName: string;
    sortOverdue: string;
    sortPromise: string;
    sortReminder: string;
    sortAsc: string;
    sortDesc: string;
    sortNote: string;
    colName: string;
    colOpen: string;
    colOverdue: string;
    colPromise: string;
    colReminder: string;
    noOpen: string;
    noOverdue: string;
    noPromise: string;
    noReminder: string;
    openCount: string;
    daysLate: string;
    promiseLine: string;
    spellingsMerged: string;
    contactHeld: string;
    openCard: string;
    empty: string;
    noMatch: string;
    truncated: string;
    countLine: string;
    linkTitle: string;
    sectionSpellings: string;
    spellingsNote: string;
    spellingCount: string;
    writtenAs: string;
    sectionOpen: string;
    openEmpty: string;
    totalsNote: string;
    totalLine: string;
    document: string;
    noDocument: string;
    due: string;
    noDue: string;
    overdueDays: string;
    remainingDays: string;
    dueToday: string;
    issued: string;
    partlyPaid: string;
    source: string;
    noSource: string;
    noSourceNote: string;
    sourceNote: string;
    rowsTruncated: string;
    sectionCollected: string;
    collectedNote: string;
    collectedEmpty: string;
    paidOn: string;
    onTimeBy: string;
    onTimeSame: string;
    lateBy: string;
    noDelay: string;
    bankLine: string;
    bankFile: string;
    sectionBehaviour: string;
    behaviourPeriod: string;
    behaviourDate: string;
    behaviourFacts: string;
    behaviourMedian: string;
    behaviourNoLate: string;
    behaviourTooFew: string;
    behaviourSample: string;
    behaviourNoDue: string;
    behaviourNoMatch: string;
    behaviourCaveat: string;
    sectionPromises: string;
    promisesNone: string;
    promisesSummary: string;
    promisesNote: string;
    promiseBy: string;
    promiseChanged: string;
    promiseMatched: string;
    promiseWithoutDay: string;
    promiseState: {
      kept: string;
      paid_after: string;
      closed_no_match: string;
      upcoming: string;
      passed: string;
    };
    sectionReminders: string;
    remindersEmpty: string;
    remindersNote: string;
    reminderLine: string;
    openReminder: string;
    sectionDecisions: string;
    decisionsEmpty: string;
    decisionsNote: string;
    decisionLine: string;
    decisionBy: string;
    decisionDocument: string;
    decisionsLink: string;
    sectionContact: string;
    contactIntro: string;
    contactPrivacy: string;
    contactEmail: string;
    contactPhone: string;
    contactPerson: string;
    contactNote: string;
    contactPhoneHint: string;
    contactSave: string;
    contactSaving: string;
    contactSaved: string;
    contactDelete: string;
    contactDeleteConfirm: string;
    contactDeleteCancel: string;
    contactDeleteAsk: string;
    contactEdit: string;
    contactNone: string;
    contactAdd: string;
    contactStoredPhone: string;
    contactChanged: string;
    contactChangedUnknown: string;
    contactOthers: string;
    contactReadOnly: string;
    contactFailed: string;
    sectionSimilar: string;
    similarLine: string;
    similarNote: string;
    similarOpen: string;
    similarMark: string;
    similarConfirm: string;
    similarConfirmYes: string;
    similarConfirmNo: string;
    similarFailed: string;
    linksTitle: string;
    linkLine: string;
    linkBy: string;
    unlink: string;
    unlinkFailed: string;
    decisionNote: string;
    needPermission: string;
    recipientMail: string;
    recipientWhatsapp: string;
    recipientPerson: string;
    recipientNone: string;
    recipientAdd: string;
    recipientEdit: string;
    recipientNote: string;
    cardOf: string;
  };
  haftalikOzet: {
    openLink: string;
    title: string;
    sheetTitle: string;
    subtitle: string;
    back: string;
    printButton: string;
    pickTitle: string;
    pickHelp: string;
    restrictedTag: string;
    company: string;
    week: string;
    weekUnknown: string;
    preparedAt: string;
    preparedBy: string;
    preparedByUnknown: string;
    hiddenNotice: string;
    restrictedNotice: string;
    footerPartial: string;
    footerPage: string;
    footerNote: string;
    notRecordedReadOnly: string;
    notRecordedFailed: string;
    recorded: string;
    obligationsTitle: string;
    obligationsNote: string;
    obligationsEmpty: string;
    groupTax: string;
    groupCheque: string;
    groupRecurring: string;
    groupInvoicesWeek2: string;
    unknownsTitle: string;
    unknownsLead: string;
    staleAccount: string;
    accountUnnamed: string;
    ledgerUpdating: string;
    balanceAge: string;
    balanceStale: string;
    preparedTitle: string;
    preparedEmpty: string;
    preparedFailed: string;
    preparedNote: string;
    preparedRow: string;
    preparedHidden: string;
    preparedAll: string;
    hideNames: string;
    hideNamesHelp: string;
    namesHiddenNotice: string;
    footerPartialNames: string;
    footerPartialBoth: string;
    preparedNamesHidden: string;
    maskCustomer: string;
    maskSupplier: string;
    maskPayee: string;
    maskParty: string;
    loading: string;
    sections: Record<string, string>;
  };
};

export const en: MessageTree = {
  product: {
    name: brand.name,
    tagline: "A company's cash route, drawn from your own documents.",
  },
  nav: {
    general: "General",
    finance: "Finance",
    analysis: "Analytics",
    csuite: "C-Suite",
    portal: "Portal",
    commandCenter: "Command Center",
    dashboard: "Dashboard",
    upload: "Upload",
    billing: "Billing",
    integrations: "Integrations",
    smmm: "Turkey accounting review",
    smmmOnay: "SMMM approvals",
  },
  provenance: {
    real: "Real",
    realHint: "Measured from a connected source or parsed file",
    estimated: "Estimated",
    estimatedHint: "Projected forward from your history",
    benchmark: "Benchmark",
    benchmarkHint: "Sector reference used for comparison",
  },
  ledger: {
    title: "Company ledger",
    body: "Every file you upload joins one record; the same money is never counted twice.",
    period: "Period",
    rows: "Records",
    revenue: "Revenue",
    expense: "Expenses",
    duplicatesTitle: "{n} records may be the same payment: left out of the totals until you decide",
    alreadyThere: "Already in the ledger: {description}",
    lastUpload: "Last upload ({file}): {new} new, {already} already in the ledger, {possible} possible duplicates.",
    openItems: "Open receivables {receivable}, open payables {payable}; {noDue} invoices have no due date.",
    settlementsTitle: "{n} bank movements may settle an invoice and await your decision",
    settlesInvoice: "Is this the payment of: {invoice} ({amount})",
    settleYes: "Yes, this invoice",
    settleNo: "No, separate money",
    keep: "Separate payment",
    exclude: "Same payment",
    actionError: "The action could not be completed.",
    periodGroup: "Period selection",
    periodShown: "Period shown",
    presetThisMonth: "This month",
    presetLastMonth: "Last month",
    presetThisQuarter: "This quarter",
    presetThisYear: "This year",
    presetLast12: "Last 12 months",
    presetCustom: "Custom range",
    customStart: "Start month",
    customEnd: "End month",
    periodLoading: "Loading period totals…",
    periodError: "The period totals could not be loaded.",
    periodRetry: "Try again",
    periodInvalidTitle: "The period is not valid",
    periodDraftBody: "The month you typed is not valid (format YYYY-MM). The totals shown are still for the last valid period; the URL is unchanged.",
    periodInvalidBody: "Choose a start and an end month; the start cannot be after the end. No totals are shown until a valid period is chosen.",
    periodEmpty: "No records in {period}. No totals are shown for this period; that does not mean zero.",
    periodOfFigure: "{period}",
    openItemsNote: "Open items are the current position, independent of the selected period.",
    futureOut: "{n} future-dated records are not included in these totals (latest {latest}). They are dated after the current month; they may be a typo or a post-dated invoice.",
    futureIn: "{n} future-dated records are included in these totals (latest {latest}). They are dated after the current month; they may be a typo or a post-dated invoice.",
    futurePartial: "This period extends past the current month and may cover some of the future-dated records (latest: {latest}). How many are included is not known.",
    periodIncomplete: "to date, month not over yet",
    monthFormatHint: "Format: YYYY-MM, e.g. 2026-03",
    monthPlaceholder: "YYYY-MM",
    futureShow: "Show with them included",
  },
  ledgerUpdate: {
    updating: "Updating the ledger…",
    updatingBody: "Your upload has been read; its rows are still being written to the company ledger. The figures below do not include it yet and will refresh by themselves.",
    stalled: "The ledger update is taking longer than expected",
    stalledBody: "The rows of your last upload have not reached the ledger yet. The system keeps retrying; the figures below do not include that upload. If this stays, contact support.",
    emptyUpload: "Upload a bank statement",
  },
  cashRadar: {
    title: "Cash radar",
    subtitle: "The next 13 weeks: open invoices against the last known bank balance.",
    startingCash: "Starting cash",
    asOf: "Statement date",
    unknownCash: "Bank balance unknown",
    unknownCashBody: "Once a bank statement with a balance column is uploaded, the radar also calculates the cash gap; until then it shows only the movements.",
    noGap: "The balance does not go below zero within 13 weeks.",
    noGapScoped: "In the accounts added to the cash, the balance does not go below zero within 13 weeks.",
    noGapPartial: "Based on what was entered, the balance does not go below zero within 13 weeks; {missing} not entered.",
    noGapPartialScoped: "Based on what was entered, in the accounts added to the cash the balance does not go below zero within 13 weeks; {missing} not entered.",
    noGapHistory: "No payments or receivables entered. Going only by outflows inferred from statement history, the balance does not go below zero within 13 weeks; rent, payroll, tax and similar payments were not entered, so this is no assurance.",
    noGapHistoryScoped: "No payments or receivables entered. Going only by outflows inferred from statement history, the balance of the accounts added to the cash does not go below zero within 13 weeks; rent, payroll, tax and similar payments were not entered, so this is no assurance.",
    gapTitle: "Cash gap",
    gapWeek: "Starts in week",
    gapLowest: "Lowest balance",
    gapActions: "What could be done",
    weekly: "Week by week",
    colWeek: "Week",
    colDates: "Dates",
    colIn: "In",
    colOut: "Out",
    colBalance: "Balance",
    colMovement: "Cumulative movement",
    csvDownload: "Download CSV",
    csvFailed: "The file could not be downloaded.",
    notCountedTitle: "Not counted in the radar",
    undatedReceivables: "Receivables with no due date",
    undatedPayables: "Payables with no due date",
    overdueReceivables: "Receivables past their expected day (not counted)",
    beyondHorizon: "Beyond 13 weeks",
    otherCurrency: "Items in another currency",
    expectedOn: "expected",
    emptyBody: "No open invoices or bank balance yet.",
    connect: "Connect my data",
    loading: "Preparing the cash radar…",
    failed: "The cash radar could not be loaded.",
    unavailableTitle: "The cash radar could not be calculated",
    unavailableNote: "No figures are shown; this screen makes nothing up.",
    briefingTitle: "Logbook",
    briefingSubtitle: "Weekly brief of three sentences written from the ledger and the radar; every number comes from a known record.",
    briefingVerified: "Bank balance verified against the statement",
    briefingActionLabel: "Recommended Action",
    briefingLoading: "Preparing the logbook…",
    simTitle: "What-If Scenario Simulator",
    simSubtitle: "Cash deficit risk and corridors, calculated with 10,000 Monte Carlo iterations.",
    simBtnSimulate: "Simulate Scenario",
    simBtnReset: "Reset",
    simDeficitRisk: "Cash Deficit Risk",
    simVar95: "Value at Risk (95% VaR)",
    simHireLabel: "New Headcount Hire",
    simShockLabel: "Revenue Change (%)",
    simDeferLabel: "Defer Payable (₺)",
    simCapexLabel: "Capex Investment (₺)",
    simCorridor: "Simulated Cash Corridor (P10 – P50 – P90)",
    simHide: "Hide",
    simEdit: "Edit Scenario",
    simHeadcountUnit: "people",
    simNetSalaryLabel: "Net Salary",
    simDeferHint: "Deferred from week 1 to week 6",
    simCapexHint: "Added to week 3",
    simCalculating: "Calculating…",
    simVolume: "Simulation Volume",
    simIterationsUnit: "iterations",
    simInsightsTitle: "Simulation Insights",
    simWeekSuffix: "Week",
    simBaseBalance: "Base Balance",
    simP10: "P10 (Pessimistic)",
    simP50: "P50 (Median)",
    simP90: "P90 (Optimistic)",
    simDeficitRiskShort: "Deficit Risk",
    grpToggleIndividual: "Individual Entity",
    grpToggleConsolidated: "Consolidated Group View",
    grpTitle: "Consolidated Group Cash Radar",
    grpSubtitle: "Calculated with intercompany transfers, loans, and receivables eliminated to prevent double-counting.",
    grpEliminatedTotal: "Eliminated Intercompany Volume",
    grpStartingCash: "Total Consolidated Cash",
    grpEliminationsTitle: "Eliminated Intercompany Items",
    grpGrossIn: "Gross Inflow",
    grpGrossOut: "Gross Outflow",
    grpEliminated: "Eliminated",
    grpNetIn: "Net Inflow",
    grpNetOut: "Net Outflow",
    grpReason: "Elimination Reason",
    grpCompanyCount: "Company Count",
    grpColCompany: "Entity",
    grpColParty: "Party",
    grpColAmount: "Amount",
    curveTitle: "Cash curve",
    curveUnit: "Weekly close",
    curveMovementUnit: "Weekly accumulated movement",
    curveAria: "Cash curve. Lowest point in week {week}: {amount}.",
    curveAriaFlat: "Cash curve; it stays at or above zero every week.",
    curveZero: "Zero line",
    lowestCash: "Lowest cash",
    lowestHistoryNote: "Only from outflows inferred from statement history; rent, payroll and tax were not entered.",
    lowestPartialNote: "Based on what was entered; {missing} not entered.",
    lowestMovement: "Lowest accumulated movement",
    periodEnd: "End of period",
    weekDetailEyebrow: "Week {week} · {start} – {end}",
    weekDetailTitle: "What makes up this week",
    weekDetailPayments: "Payments",
    weekDetailCollections: "Collections",
    weekDetailChequeIn: "Cheque/note received · only if collected",
    weekChequeIn: "cheque, only if collected: {amount}",
    weekChequeOut: "cheque/note we gave: {amount}",
    curveCheque: "Dashed line: if the cheque is collected",
    weekDetailChequeOut: "Cheques/notes we gave",
    chequeIfCollected: "if the cheque is collected",
    chequeGapLowest: "This assumes the cheque is collected; if it is not, the lowest point is {amount}.",
    chequeGapWeek: "This assumes the cheque is collected; if it is not, the balance goes below zero in week {week} and the lowest point is {amount}.",
    chequeClear: "If the cheque is collected the cash stays above zero; if it is not, it shows below zero in week {week}.",
    chequeClearMissing: "{missing} not entered.",
    weekDetailEmpty: "No recorded movement for this week.",
    weekDetailItem: "Unnamed item",
    weekDetailLate: "overdue",
    weekPick: "Show week {week}",
    openSources: "Open the source documents",
    answerGap: "Your cash goes negative in week {week} ({start} – {end}). {lowest}",
    lowestSame: "The lowest point is {amount}.",
    lowestLater: "The lowest point is at the end of week {lowWeek}: {amount}.",
    answerClear: "Your cash does not go negative in the weeks ahead.",
    answerClearScoped: "In the {n} accounts added to the cash, the balance does not go below zero in the weeks ahead.",
    answerPartial: "Based on what was entered, your cash does not go below zero; {missing} not entered.",
    answerPartialScoped: "Based on what was entered, in the {n} accounts added to the cash the balance does not go below zero; {missing} not entered.",
    missingRent: "rent",
    missingPayroll: "payroll",
    missingTax: "tax",
    missingAnd: " and ",
    answerHistory: "Calculated from the {date} balance and outflows that recurred in the past. Rent, payroll and tax payments were not entered; the table changes once they are.",
    answerHistoryScoped: "Calculated from the {date} balance of the {n} accounts added to the cash and outflows that recurred in the past. Rent, payroll and tax payments were not entered; the table changes once they are.",
    leftOutSummary: "{n} accounts are not added to the cash: {names}.",
    leftOutNegative: " {k} of them have a last known balance below zero.",
    roadmapNote: "The route is always computed from the latest uploaded documents.",
    tagEstimated: "estimated",
    tagAssumed: "assumed",
    tagReasonLabel: "Why estimated: {reason}",
    reasonRecurring: "A similar payment was seen in each of the last {months} months; median {median}, on day {day} of the month.",
    reasonTax: "Median of your {count} past tax/social security payments: {median}.",
    reasonTaxUnverified: " Due day not verified: have your accountant confirm it.",
    reasonTaxVerified: " Due day verified in an official source: {source}, {date}.",
    reasonDelay: "This customer has paid invoices {days} days late on average; the date is the due date plus that delay.",
    reasonOverdue: "A payable past its due date ({due}). The documents do not say when it will be paid; it is placed in week 1.",
    reasonPlan: "An approved payment-plan change ({planned}) is taken as the expected date. Due date on the document: {due}.",
    reasonFallback: "This date and amount come from a rule, not from a document.",
    taxUnverifiedNote: "For some tax and social security rows the due day could not be verified in an official source: have your accountant confirm it. Amounts are estimates from your past payments.",
    cashAsOf: "Cash according to the {date} statement",
    staleTitle: "This balance rests on a statement {days} days old",
    staleBody: "Movements since {date} are not in the balance; your real cash may differ.",
    staleUpload: "Upload a newer statement",
    cashAsOfAccounts: "{n} account(s), statement of {date}",
    lastKnownBalance: "Last known balance",
    lastKnownAsOf: "According to the {date} statement ({days} days ago)",
    staleVerdict: "Last statement {date} — {days} days ago. This week's cash position cannot be stated from this data.",
    staleVerdictUpload: "Upload a current statement",
    staleWeeksNote: "These are only the known scheduled obligations; they are not netted against a current balance.",
    leftOutLine: "{account}: last statement {date} ({days} days ago), balance {amount} — not added to the cash because it is not current.",
    leftOutUpload: "Upload a current statement",
    leftOutUnnamed: "Unnamed account",
    basisKnown: "documented",
    basisEstimated: "estimated",
    basisAssumed: "assumed",
    awaitingTitle: "Waiting for your decision",
    awaitingRows: "Rows to review",
    awaitingDocuments: "Possible duplicate documents",
    awaitingOpen: "Decide",
    heldReview: "Review the documents and decide",
    runwayTitle: "Cash runway",
    runwayUnavailable: "Runway not computed: the company cash radar could not be read right now.",
    runwayMonths: "{n} months",
    runwayBeyond: "longer than {n} months",
    runwayUnknown: "Unknown",
    runwayStaleText: "Cash runway: unknown — the last statement is {n} days old. It is worked out once a current statement is uploaded.",
    runwayCritical: "Critical",
    runwayWarning: "Warning",
    runwayAssumed: "Assumption",
    runwayHow: "How it was worked out, and the assumption",
    runwayAssumedHint: "Part of this figure rests on an assumption, stated below. It is not a measurement.",
    runwayDetails: "How it was worked out",
    accountsTitle: "Accounts in the starting cash",
    accountBehind: "{days} days older than the newest statement",
    otherCurrencyBalancesTitle: "Bank balances in other currencies",
    otherCurrencyBalancesNote: "Shown on their own, not converted and not added to the cash above.",
    unprovenTitle: "Statements left out of the balance",
    unprovenNote: "Their running balances could not be proven, so they are not counted; they can be counted once the waiting rows are answered or a statement that reconciles is uploaded.",
    openingAssumed: "The balance rests on weak evidence and is taken as an assumption:",
    accountQuestionLink: "Question: are these the same account?",
    identityUncertainNote: "Statements that may be one account are not added together; only the newest balance is counted.",
    runwayAttention: "Attention",
    runwayUploadLink: "Upload a new statement",
    reasonTaxMerged: "The recurring payment in your statements and the tax calendar were counted as one obligation: amount from the statements ({median}, last {months} months), date from the tax calendar.",
    sourcesLabel: "Merged sources: {sources}",
    gapTitleKnownOnly: "Gap with known payments only",
    answerGapNoReceivables: "No receivables are recorded; only known payments were deducted. With those payments the balance shows below zero in week {week} ({start} – {end}). {lowest}",
    runwayUnderMonth: "Under 1 month",
    runwayCashGone: "Cash has run out",
    runwayCashGoneAssumed: "Cash appears to have run out per the last statement",
  },
  takvim: {
    title: "Payment calendar",
    subtitle: "Move a payment to another week and see how your cash changes. This is a scenario: it does not change your real payment plan or the base forecast.",
    needBalance: "A scenario needs a proven bank balance. Upload a statement with a balance column.",
    connect: "Connect documents",
    noPayables: "No payments this week",
    weekLabel: "Week {n}",
    closing: "Closing",
    earlier: "{name}: bring forward one week",
    later: "{name}: delay one week",
    reset: "Reset the scenario",
    lowestBase: "Lowest cash in the base forecast",
    lowestScenario: "Lowest cash in the scenario",
    difference: "Difference",
    moved: "{n} payments moved",
    readOnlyHint: "With read-only access payment dates cannot be moved; this screen only shows the weeks.",
    dragHint: "Drag a payment to another week, or shift it one week with the buttons.",
    toRoute: "Back to the cash route",
    byPlan: "per approved plan",
    failed: "The payment calendar could not be read.",
    send: "Send for approval",
    apply: "Change the plan",
    sent: "The proposal was sent for approval. Until it is approved the route uses the old date.",
    applied: "The payment plan was changed.",
    sendNote: "Reason (optional)",
    sendFailed: "The proposal could not be sent.",
    toDate: "New date: {date}",
  },
  onay: {
    title: "Pending approvals",
    subtitle: "The system does not guess an item it is unsure of; it leaves the choice to you. Until you approve, that item stays out of the route.",
    empty: "No match or possible duplicate is waiting for your decision right now.",
    failed: "Pending approvals could not be read.",
    movement: "Bank movement",
    candidate: "Invoice it may close",
    dueOn: "due {date}",
    noCounterparty: "No counterparty",
    accountAskedHere: "This file ({file}) states no account number. It looks the same as {n} rows of the upload «{other}»: is it a statement of the same account, or of another account?",
    accountAskedThere: "The file «{other}» stated no account number. {n} rows of this file ({file}) look the same as it: is it a statement of the same account, or of another account?",
    accountSame: "Same account: {n} rows are not added",
    accountOther: "Another account: {n} rows are added",
    accountNote: "Until you answer, these rows are in no total.",
    duplicateHint: "This record looks like one uploaded earlier. If it is the same payment it stays out of the totals.",
    actionFailed: "Your decision could not be saved. Try again.",
    oneTapStart: "Decide with one tap",
    oneTapLabel: "Decisions one by one",
    oneTapCounter: "DECISION {i} / {n}",
    oneTapPrompt: "Which is right? A tap is enough.",
    oneTapSkip: "Not sure, I will look at my desk",
    oneTapBack: "Back to the list",
    oneTapDoneLabel: "Decisions done",
    oneTapDoneTitle: "Every decision is made",
    oneTapDoneBody: "The route was recalculated with your decisions.",
    oneTapSkippedTitle: "{n} decisions left for the desk",
    oneTapSkippedBody: "They will wait for you on this screen on your desktop.",
    oneTapRoute: "Open the cash route",
    kindSettlement: "Does this bank movement close this invoice?",
    kindDuplicate: "This record may have been uploaded before",
    kindPlan: "Payment date change",
    planTitle: "Payment plan change proposals",
    planHint: "A payment date changes only if an owner or an admin approves. Until then the route is calculated with the old date.",
    planMove: "{from} → {to}",
    planBy: "Proposer's note: {note}",
    planApprove: "Approve",
    planReject: "Reject",
    planWithdraw: "Withdraw",
    planReason: "Reason (optional)",
    planWaiting: "Awaiting a decision: an owner or an admin can approve.",
    actionNotConnected: "This action is not connected yet — nothing was done.",
    accountQuestionsTitle: "{n} bank statement question: are they one account?",
    accountQuestionsBody: "Nothing says whether these statements belong to the same bank account, so they are never added together. Until you answer, only the newest balance is used and the runway is shown as an assumption.",
    accountQuestionAsk: "Do these statements belong to the same bank account?",
    accountQuestionSame: "Same account",
    accountQuestionDifferent: "Different accounts",
    accountQuestionOwnerOnly: "The owner or an admin answers this question.",
    accountQuestionFailed: "The answer could not be saved.",
  },
  ooda: {
    label: "Weekly loop",
    eyebrow: "OBSERVE · ORIENT · DECIDE · ACT",
    motto: "Observe, orient, decide, act. Then again.",
    steps: [
      { letter: "I", verb: "OBSERVE", title: "Documents", href: "/baglan" },
      { letter: "II", verb: "ORIENT", title: "Cash route", href: "/nakit-radari" },
      { letter: "III", verb: "DECIDE", title: "Pending approvals", href: "/onay" },
      { letter: "IV", verb: "ACT", title: "Reports", href: "/reports" },
    ],
  },
  menu: {
    groups: {
      hafta: "Week",
      ayarlar: "Settings",
      deneysel: "Experimental",
    },
    closedInPilot: "This screen is closed in the pilot: its results rest on assumptions and are not part of what the pilot promises.",
    experimentalNotice: "Experimental screen: the results here rest on assumptions and are not part of the weekly summary.",
    more: "More",
    items: {
      takvim: "Payment calendar",
      onay: "Awaiting approval",
      baslangic: "Getting started",
      commandCenter: "Command Center",
      buHafta: "This week",
      nakitRadari: "Cash route",
      cekSenet: "Cheques and notes",
      bulten: "Logbook",
      kurumsallasma: "Institutionalisation",
      iliskiliTaraf: "Related parties",
      dashboard: "Dashboard",
      baglan: "Documents",
      upload: "Upload",
      pnl: "P&L",
      cashflow: "Cash Flow",
      forecast: "Forecast",
      budget: "Budget",
      tax: "Tax",
      trends: "Trends",
      anomalies: "Anomalies",
      transactions: "Transactions",
      monteCarlo: "Monte Carlo",
      workingCapital: "Working Capital",
      breakEven: "Break-Even",
      cohort: "Cohort",
      cfo: "CFO View",
      cto: "CTO View",
      ceo: "CEO View",
      cmo: "CMO View",
      coo: "COO View",
      chro: "CHRO View",
      risk: "Risk",
      cascade: "Cascade Sim.",
      compliance: "Compliance",
      audit: "Internal Audit",
      sensitivity: "What-If",
      tetikler: "Triggers",
      chat: "CFO Chat",
      reports: "Reports",
      intelligence: "Intelligence",
      simulation: "Simulation",
      integrations: "Integrations",
      templates: "CSV Templates",
      trVertical: "TR Autopilot (L3)",
      smmm: "Turkey accounting review",
      smmmOnay: "SMMM approvals",
      billing: "Billing",
      alerts: "Alerts",
      workspace: "Settings",
      pilot: "Pilot Program",
      kararlar: "Decision history",
      customers: "Customers",
      privacy: "Data and privacy",
      bekleyenKayitlar: "Held records",
    },
  },
  buHafta: {
    title: "This week",
    subtitle: "The week's management on one screen: your cash, payments, collections and what waits for you. Everything comes from your records; missing information is shown as missing.",
    loading: "Loading…",
    failed: "This section could not be loaded",
    retry: "Try again",
    cashTitle: "Cash position",
    cashOpenRadar: "Open the radar",
    cashConnect: "Upload a bank statement",
    briefingTitle: "This week's task",
    briefingNone: "There is nothing to answer this week.",
    payablesTitle: "Payable this week",
    payablesEmpty: "No payments with a known date.",
    payablesDue: "Falling due this week",
    partlyEstimated: "{amount} estimated",
    payablesLate: "Past due, unpaid",
    payablesLateNote: "Their day has passed; the document does not say when they will be paid, so the radar puts them all in the first week.",
    proposeDate: "Propose a new date",
    receivablesTitle: "To collect this week",
    receivablesEmpty: "No open invoices.",
    heldInvoicesAnswer: "Answer the question",
    overdueOrderRule: "Order within each group: the largest amount first, then the most days late.",
    overdueNotCounted: "Overdue receivables not counted",
    receivablesWeek: "Expected this week",
    receivablesOverdue: "Overdue receivables",
    daysLate: "{n} days late",
    overdueTag: "overdue",
    dueOn: "Expected on",
    noName: "Name not given",
    waitingTitle: "Waiting for you",
    waitingOpen: "Open approvals",
    notIncludedTitle: "Not counted",
    notIncludedEmpty: "Nothing is left out of the count.",
    otherCurrencyTitle: "Items in other currencies",
    otherCurrencyNote: "Currencies are shown separately; they are not converted or added.",
    otherReceivable: "Receivable",
    otherPayable: "Payable",
    otherRecurring: "Recurring payment",
    otherTax: "Tax",
    otherCount: "{n} items",
    otherBalances: "Bank balances in other currencies",
    othersWithoutAmount: "{n} items are in other currencies; their amounts could not be read.",
    ageing1: "1–30 days late",
    ageing2: "31–60 days late",
    ageing3: "More than 60 days late",
    ageingUnknown: "Due date unknown",
    ageingUnknownNote: "Invoices with no due date. Whether they are late cannot be said, so they are not placed in a day range.",
    ageingCount: "{n} invoices",
    ageingCountOne: "1 invoice",
    dueDate: "Due",
    chaseAction: "I called / reminded them",
    chaseNoteLabel: "Short note (optional)",
    chaseSave: "Save",
    chaseCancel: "Cancel",
    chaseSaving: "Saving…",
    chaseDone: "Called: {date}",
    chaseStatement: "Your own statement; it does not mean payment was received and does not change the amount or the expected day.",
    chaseUndo: "Undo",
    chaseFailed: "The mark could not be saved.",
    chaseUndoFailed: "The mark could not be undone.",
    chasesFailed: "The reminder marks could not be loaded; rows may look unmarked.",
    chasePromiseLabel: "Promised date (optional)",
    chasePrivacyHint: "No person's name or personal data is expected in this field; only what is needed is noted.",
    chaseAgain: "Record a new call",
    chasePromise: "Promised: {date}",
    promisePassed: "Promised date passed ({n} days)",
    promiseMatched: "Payment matched ({date})",
    chaseHistory: "History ({n})",
    chaseHistoryCalled: "Called",
    chaseHistoryWithdrawn: "Mark taken back",
    sortPromisePassed: "Passed promises first",
    customerDelay: "Over the last {n} invoices they paid on average {avg} (earliest {min}, latest {max}). This describes the past, not what comes next.",
    delayAfter: "{n} days after the due date",
    delayBefore: "{n} days before the due date",
    delayOnDue: "on the due date",
    promisesTitle: "Promised collections",
    promisesEmpty: "There is no recorded payment promise for this week or last week.",
    promisesThisWeek: "Collections promised for this week",
    promisesBroken: "Promises that have passed",
    promisesBrokenNote: "The promised date has passed and the receivable is still open.",
    promisesKept: "Paid by their promise (last week)",
    promisesKeptNote: "Two dates side by side: the promised date and the date of the matched bank payment.",
    promisesPromisedOn: "Promised date: {date}",
    promisesMatchedOn: "Matched bank payment: {date}",
    promisesDaysSince: "{n} days since the promised date",
    promisesMoved: "Promised date changed {n} times",
    promisesRecordedBy: "Recorded by: {name}",
    promisesTotal: "Total",
    promisesFailed: "The promised collections could not be loaded; this section may look empty.",
  },
  reminder: {
    sectionTitle: "Payment reminder drafts",
    sectionNote: "A ready text is built from your records for customers with overdue receivables. You edit it, copy it and send it yourself from your own e-mail or WhatsApp; Tiphys sends no message.",
    loading: "Loading…",
    failed: "The draft list could not be loaded",
    retry: "Try again",
    empty: "No customer has an overdue receivable; there is no draft to prepare.",
    selectCustomer: "Select the draft for {name}",
    selectedCount: "{n} customers selected",
    openOne: "Open the draft",
    openSelected: "Open the drafts one by one for the selected",
    openFromRow: "Reminder draft",
    itemCount: "{n} items",
    maxLate: "up to {n} days overdue",
    notSuggestedShort: "The promised day has not come; no reminder is suggested for now",
    lastPrepared: "Last prepared: {date}, {tone}",
    dialogTitle: "Payment reminder draft",
    dialogDescription: "Edit the text, copy it or open it in your own app. Tiphys does not send it.",
    step: "Customer {i} of {n}",
    next: "Next customer",
    finish: "Finish",
    close: "Close",
    toneLabel: "Tone",
    tones: {
      nazik: "Gentle reminder",
      ikinci: "Second reminder",
      son: "Final reminder",
    },
    toneNote: "All three tones are polite; none contains a threat, a legal step, interest or a penalty (we do not know the contract).",
    promiseUpcoming: "A payment was promised for {date}; that day has not passed. A reminder is not suggested for now.",
    promisePassed: "A payment was promised for {date}; that day has passed and the receivable is still open.",
    promiseSeveral: "Different promised days are recorded for the items: {dates}. The text names no promised day.",
    promiseNote: "The promise is your own recorded statement; it does not mean payment was received.",
    showAnyway: "Show the draft anyway",
    subjectLabel: "Subject",
    bodyLabel: "Message text (you can edit it)",
    editedNote: "The text that is copied and opened through the links is the current text in the box.",
    resetText: "Rebuild the text",
    copy: "Copy the text",
    copied: "Copied",
    copyFailed: "Could not copy; select the text and copy it yourself.",
    openMail: "Open in your e-mail app",
    openWhatsapp: "Open in WhatsApp",
    linksNote: "These links only open your own app. The records hold no e-mail address or phone number for the customer, so none is filled in; you choose the recipient and you send it.",
    recordFailed: "The note that it was prepared could not be saved; the text can still be used.",
    fullTableTitle: "Table of all items ({n} items)",
    fullTableNote: "The message lists the first {listed} items and says \"and {hidden} more\"; the whole list is in this table.",
    copyTable: "Copy the table",
    basisTitle: "The records the draft is based on",
    basisNote: "Each line comes from an open receivable record; the amount is the part still unpaid.",
    basisDocument: "Invoice no. {no}",
    basisNoDocument: "invoice number is not on record",
    basisDue: "Due: {date}",
    basisIssued: "Issued: {date}",
    basisDays: "{n} days overdue",
    basisInMessage: "written in the message",
    basisOnlyTable: "only in the table",
    basisTruncated: "There are many records, so only the first are shown.",
    totalsTitle: "Total by currency (never added together)",
    totalLine: "{amount} ({n} items)",
    unknownsTitle: "What the records do not say, and what to check",
    unknown: {
      document_no_missing: "{n} items have no invoice number on record; they are written without one.",
      no_due_date: "{n} open receivables have no due date on record; they are not in the draft.",
      payment_note: "{n} items carry the document's own payment-terms note; the due date may not cover the whole amount. Check before sending.",
      partly_paid: "{n} items are partly paid; the amount written is what is left.",
      promise_dates_differ: "Different promised days are recorded for the items; the text names none.",
      earlier_reminder_not_recorded: "No earlier draft or \"I called / reminded them\" mark is on record for this customer; check the \"as before\" wording of this tone before sending.",
      contact_not_held: "The customer's e-mail address and phone number are not on record; you choose the recipient.",
      contact_email_not_held: "The customer card has no e-mail address; you choose the e-mail recipient.",
      contact_phone_not_held: "The customer card has no phone number; you choose the WhatsApp number.",
      dispute_not_tracked: "Whether the receivable is disputed is not kept in the records; check it yourself before sending.",
    },
    noItems: "This customer has no overdue receivable; no draft was built.",
    noCustomer: "This record has no customer name; a draft cannot be prepared.",
    draftFailed: "The draft could not be loaded",
    historyTitle: "Prepared reminders",
    historyEmpty: "No draft has been prepared for this customer yet.",
    historyLine: "{date} · {tone} · {n} items · {action}",
    historyBy: "{name}",
    actions: {
      copied: "draft prepared, copied",
      mail_opened: "draft prepared, opened in the e-mail app",
      whatsapp_opened: "draft prepared, opened in WhatsApp",
    },
    historyNote: "This list only shows that you prepared a draft; Tiphys cannot know whether the message was sent.",
  },

  cekSenet: {
    title: "Cheques and notes",
    subtitle: "The cheques and notes you gave and received, in due-date order. What you enter is your own statement; only confirmed bank matches are shown as matched.",
    payableTitle: "Given by us (to pay)",
    receivableTitle: "Received by us (to collect)",
    groupOverdue: "Past due",
    groupThisWeek: "This week",
    groupNext30: "Next 30 days",
    groupLater: "Later",
    groupUndated: "No due date",
    groupMatched: "Matched in the bank",
    statusNotDue: "Not yet due",
    statusDueToday: "Due today",
    statusOverdueUnmatched: "Past due, no matching bank movement",
    statusMatched: "Matched in the bank ({date})",
    statusNoDueDate: "No due date",
    proposedMatch: "A possible bank match was proposed and waits for your answer.",
    ownerStated: "Your statement",
    kindCheque: "Cheque",
    kindNote: "Note",
    totalsHeading: "Total (each currency on its own)",
    totalLine: "{count} · {amount}",
    noneInDirection: "Nothing in this direction.",
    empty: "No cheque or note has been entered yet. With “Add cheque/note” you can enter one you gave or received, with its amount and due date; what you enter is included in the cash radar.",
    emptyReadOnly: "No cheque or note has been entered yet. Members who may change data can add them.",
    add: "Add cheque/note",
    fType: "Type",
    fDirection: "Direction",
    dirPayable: "Given by us",
    dirReceivable: "Received by us",
    fCounterparty: "Counterparty",
    fAmount: "Amount",
    fCurrency: "Currency",
    fDue: "Due date",
    fBank: "Bank (optional)",
    fNumber: "Cheque/note number (optional)",
    fNote: "Note (optional)",
    choose: "Choose",
    amountHint: "E.g. 12.500,75: use a comma for the decimals.",
    amountInvalid: "Write the amount like 12.500,75.",
    formStatement: "This entry is kept as your own statement; it has not been checked against the bank.",
    save: "Save",
    saving: "Saving…",
    dismiss: "Cancel",
    saveFailed: "The entry could not be added. Check the fields and try again.",
    cancelAction: "Cancel entry",
    cancelReason: "Reason",
    cancelSave: "Record cancellation",
    cancelNote: "The cancellation is not erased: it stays in the decision record with its reason.",
    cancelFailed: "It could not be cancelled; a bank match may exist for it.",
    cashTitle: "Link to cash: the next 30 days",
    radarIncluded: "Not in today's balance; on its due date it shows in the cash route as 'if collected'.",
    radarIncludedGiven: "A cheque or note we gave is not deducted from today's balance; on its due date it shows in the cash route as an outflow.",
    weekFact: "{start} – {end}",
    radarSource: "(from the cash radar)",
    negative: "The projected balance at week end goes below zero.",
    notInCurrency: "{count} items are in another currency and are not included in this balance.",
    notInNoDate: "{count} items have no due date and are not included in this balance.",
    notInOther: "{count} items are beyond the radar's 13-week horizon or an overdue receivable and are not included in this balance.",
    weekBalance: "Projected balance at week end, after these are paid",
    weekDue: "Cheques/notes we gave that fall due this week",
    weekDueLater: "Cheques/notes we gave that fall due on these dates",
    balanceUnknown: "unknown (no bank balance)",
    noDueSoon: "No cheque or note we gave falls due in the next 30 days.",
    radarFailed: "The cash radar could not be read; this part cannot be shown.",
    weekLine: "Cheques/notes due this week: {count}",
    weekLineLink: "Open cheques and notes",
    weekLineFailed: "Cheque/note information could not be read.",
    bulkOpen: "Add in bulk",
    bulkTitle: "Add cheques and notes in bulk",
    bulkIntro: "Copy from Excel and paste, or upload an .xlsx / .csv file. Columns: type, direction, counterparty, amount, currency, due date; bank / drawer and number are optional. The currency must be written on every row; the system assumes none. At most {max} rows at a time.",
    bulkPasteLabel: "Paste from Excel (with the header row)",
    bulkFileLabel: "or choose a file (.xlsx, .csv)",
    bulkTemplateXlsx: "Download the empty template (Excel)",
    bulkTemplateCsv: "Download the empty template (CSV)",
    bulkTemplateFailed: "The template could not be downloaded. Try again.",
    bulkPreview: "Preview",
    bulkReading: "Reading…",
    bulkNothing: "Paste some text or choose a file first.",
    bulkColNo: "Row",
    bulkColTick: "Add",
    bulkColBank: "Bank / drawer",
    bulkColNumber: "Number",
    bulkColStatus: "Status",
    bulkStatusOk: "Ready",
    bulkStatusMissing: "Missing field",
    bulkStatusUnreadable: "Could not be read",
    bulkStatusDuplicate: "May be a duplicate",
    bulkRowTick: "Add row {n}",
    bulkRecheck: "Check the corrections again",
    bulkRechecking: "Checking…",
    bulkDirty: "You changed some rows; check them again before adding.",
    bulkSummary: "{ticked} rows ticked · {problems} rows with a problem · {duplicates} rows may be duplicates",
    bulkDuplicateNote: "Rows that may be duplicates start unticked; tick one if you still want to add it.",
    bulkAllOrNone: "All ticked rows are added in one step; if one cannot be added, none is.",
    bulkConfirm: "Add the {n} ticked rows",
    bulkAdding: "Adding…",
    bulkDone: "{n} cheques/notes added. They are kept as your own statement; none has been checked against the bank.",
    bulkBack: "Start over",
    bulkClose: "Close",
  },
  bulten: {
    title: "Logbook",
    subtitle: "This week's cash answer: three sentences written from the cash radar's figures.",
    week: "Week",
    loading: "Preparing the logbook…",
    failed: "The logbook could not be loaded.",
    emptyTitle: "No logbook entry yet",
    emptyBody: "No bank balance or open invoice is known for this company. Rather than invent something, no entry was written for this week.",
    connect: "Connect my data",
    fallbackNote: "The text was written from a fixed template; the figures come from the radar.",
    unknownBalance: "The bank balance is unknown: the logbook states no balance.",
    answerTitle: "What did you do about this week?",
    done: "Done",
    deferred: "Later",
    dismissed: "Not needed",
    saving: "Saving…",
    saved: "Your answer was saved.",
    saveFailed: "The answer could not be saved:",
    radarCounted: "The radar counts: {items}.",
    radarCountedOnlyInvoices: "The radar counts recorded open invoices only; it added no rent, payroll or tax line.",
    radarCountedRecurring: "rent, payroll and other recurring payments",
    radarCountedTax: "tax and social-security obligations",
    radarNotCounted: "It does not count: {items}.",
    radarNotCountedNone: "The radar reports no item it leaves out.",
    radarFullList: "The full list is on the Cash Radar page.",
    radarLink: "Open the Cash Radar",
    eyebrow: "Monday · {start} – {end} · this week's answer",
    statToday: "Cash today",
    statNet: "Net change this week",
    statEnd: "Cash at week end",
    statEndWithoutLate: "Cash at week end if the late customer's {amount} does not arrive",
    statNext: "Next payment",
    routeTitle: "Cash route",
    routeLink: "The whole route",
    approvalsTitle: "Your decision",
    approvalsBody: "{n} items wait for your decision. Where the system is unsure, it asks you before a figure enters the forecast.",
    approvalsLink: "Review pending approvals",
    noApprovals: "No decision is waiting for you right now.",
    release: {
      title: "Briefing e-mail",
      week: "Week: {week}",
      heldAccountant: "This week's e-mail is waiting for your approval. It does not go to the company owner until you release it.",
      heldOwner: "The e-mail is waiting for your accountant's approval. The briefing is always visible here; it reaches you by e-mail once your accountant releases it.",
      sending: "Approved, the e-mail is being sent.",
      sent: "The e-mail was sent.",
      alreadyReleased: "This e-mail had already been released.",
      action: "Release the e-mail",
      confirmTitle: "Send the e-mail?",
      confirmBody: "The briefing for {week} will be e-mailed to the company owner. Make sure you have reviewed the figures first.",
      confirm: "Yes, send",
      cancel: "Cancel",
      forbidden: "Only the company's accountant can release this e-mail. You are not registered as an accountant for this company.",
      failed: "The e-mail could not be released. Try again in a moment.",
      changedTitle: "The figures changed since this e-mail was written",
      changedBody: "Nothing was sent. The e-mail was written from older figures; these changed. Send the refreshed version only if it looks right.",
      changedConfirm: "Send the refreshed e-mail",
      changeLine: "{label}: {old} → {new}",
    },
    savedDoneUnverified: "Saved as your statement that you did it. It counts as confirmed only once a bank statement line shows it.",
    recorded: "Your answer is on record: {answer}.",
    previousAnswer: "Your answer to the earlier suggestion: {answer} — {subject}, {date}.",
    lastWeekAnswer: "Your answer last week: {answer} — {date}.",
    earlierAnswer: "Your earlier answer to this suggestion: {answer} — {date}.",
    carriedAnswer: "You gave this answer on {date}; the suggestion came again this week, so we did not ask again.",
    change: "Change",
  },
  reviewQueue: {
    title: "{n} analyses await your approval",
    body: "You have the final say on these results: they are below the confidence threshold and await your approval. Once approved they are written to the company view and the next analyses start.",
    approve: "Approve",
    approveNamed: "Approve the view after {file}",
    approveEffect: "Approving writes this view into the company's current figures; rejecting leaves it out. A later upload recalculates it.",
    fileLabel: "Computed after the file: {file}",
    noFile: "The file this view was computed after is not on record.",
    reject: "Reject",
    ownerOnly: "That did not go through. Only the company owner can make this decision.",
    status: "Awaiting approval",
    goToQueue: "Go to pending approvals",
    heldNotice: "The result is ready but not yet in the company view: it awaits the owner's approval on the Pending approvals page.",
    technicalStatus: "An analysis step could not finish; results may be incomplete. This is not a decision for you. If it happens again, write to us through Feedback at the top right.",
    technicalStatusNamed: "{steps} could not finish; figures that depend on it may be missing. This is not a decision for you. If it happens again, write to us through Feedback at the top right.",
    technicalSteps: {
      data_ingestion: "Reading the file", pnl: "The income statement", cashflow: "The cash flow", forecast: "The forecast",
      anomaly: "The unusual-movement check", multi_period: "The month-to-month comparison", tax: "The tax calendar",
      budget: "The budget", alert: "The alerts", reconciliation: "The figure check", report: "The report",
    },
    technicalAction: "Upload the same file again",
  },
  ruleFeedback: {
    badgeRule: "Your rule",
    badgeRuleHint: "A rule you saved decided this category.",
    badgeEdit: "Edited",
    badgeEditHint: "A person changed this category by hand.",
    bannerTitle: "Your rule changes {n} analyses",
    bannerBody: "Their dashboards were computed with the old categories. Rerunning processes their files again with your rules.",
    rerun: "Rerun analyses",
    rerunning: "Starting reruns…",
    queued: "{n} analyses queued.",
    partial: "{ok} of {n} analyses started; sealed or in-review analyses were skipped.",
    dismiss: "Dismiss",
  },
  authAtlas: {
    ariaLabel: "Decision map: company data flows through the CFO, Risk and CEO agents, is independently verified, then becomes a decision.",
    caption: "From data to decision — every figure traceable to its source.",
    ledger: "Ledger",
    invoices: "e-Invoice",
    bank: "Bank",
    cfo: "CFO",
    risk: "Risk",
    ceo: "CEO",
    verifier: "Verification",
    decision: "Decision",
  },
  demo: {
    preparing: "Preparing demo…",
    failedRetry: "Could not start — try again",
    sandboxTag: "Sandbox · Logo Tiger 2024",
    bannerTitle: "Explore the full C-suite analysis loop without uploading data",
    bannerBody: "Start anomaly review, cash-flow stress testing and the board summary on 12 months of realistic SME accounting data in one click.",
    specPnl: "12-month P&L",
    specAnomalies: "Anomaly review",
    specMonteCarlo: "Monte Carlo runway",
    starting: "Starting analysis…",
    startSample: "Start sample company analysis",
    startFailed: "Could not start the demo.",
    sampleLabel: "Sample data — Örnek Ticaret A.Ş. (fictitious company)",
    sampleApprovedNote: "The USD statement was held at the confidence gate; the demo setup approved it, not the system on its own.",
  },
  decisionPacket: {
    unavailable: "Could not be calculated",
    unavailableReason: "Could not be calculated: {reason}",
    noData: "no data",
    assumptionBased: "based on an assumption",
    unknownFigure: "unknown",
    revenueYear: "Revenue, 12 months",
    revenueOfPeriod: "Revenue ({period})",
    periodRange: "{from} – {to}",
    topExpense: "Largest expense",
    categories: {
      salary: "Salaries", rent: "Rent", utilities: "Utilities", marketing: "Marketing", technology: "Technology",
      other_expense: "Other expense", cogs: "Cost of goods sold",
    },
  },
  macroStress: {
    title: "TCMB macro indicators & FX/rate shock simulator",
    subtitle: "Deterministic effect of exchange-rate and interest shocks on runway and borrowing cost",
    sourceTag: "TCMB EVDS",
    refresh: "Refresh",
    usdTry: "USD / TRY",
    eurTry: "EUR / TRY",
    policyRate: "Policy rate",
    inflation: "Annual CPI",
    paramsTitle: "Shock scenario",
    usdShock: "USD rate increase (%)",
    eurShock: "EUR rate increase (%)",
    rateDelta: "Interest change (basis points)",
    delayDays: "Collection delay",
    daysValue: "+{n} days",
    outputTitle: "Simulation output",
    stressedRunway: "Runway under stress",
    runwayDelta: "Runway change",
    monthsValue: "{n} mo",
    noRunwayLimit: "No limit",
    runwayUnknown: "Not computable: your cash runway is unknown",
    unavailable: "data unavailable",
    sourceUnavailable: "Current exchange-rate and interest data could not be fetched from the TCMB. The simulator below uses only your own figures and the shocks you choose, not market data.",
    cashTurnsNegative: "Monthly cash flow turns negative under this shock",
    monthlyIncrease: "Extra monthly cash out (FX + interest + delay):",
    perMonth: "/ month",
    recsTitle: "Suggested actions",
    noBaseline: "Run a CFO analysis first — the simulator only stresses your own figures, never sample numbers.",
    loadError: "Could not load the simulation.",
    estimateBasis: "Rule-based model on your last CFO analysis",
    assumptionsNote: "Assumptions: {fx}% of opex in FX, debt ≈ {debt} months of opex, based on {months} months of data.",
    risk: {
      CRITICAL: "Critical cash risk",
      HIGH: "High risk",
      MODERATE: "Moderate risk",
      LOW: "Low risk",
      CASH_NEGATIVE: "Cash flow turns negative",
    },
    recs: {
      fx_contracts_to_try: "Negotiate FX-priced cloud/SaaS contracts into annual TRY commitments.",
      fx_hedge: "Consider a forward or futures hedge for your open FX position.",
      fixed_rate_loans: "Move floating-rate loans to fixed, or review early repayment options.",
      early_payment_discount: "Offer large customers an early-payment discount (2–3%) to shorten collection.",
    },
  },
  analytics: {
    macro: {
      title: "TCMB Macroeconomic Indicators",
      policyRate: "Policy Rate",
      inflation: "Inflation",
      ufe: "PPI",
      repoRate: "Repo Rate",
      loadError: "TCMB data could not be loaded",
      wacc: "Real Cost of Capital",
      noData: "no data",
    },
    benchmark: {
      title: "{company} — Sector Benchmark",
      percentiles: "P25 / company / P75",
      strengths: "Strengths",
      improvements: "Areas for Improvement",
      loadError: "Benchmark data could not be loaded",
      metricNames: {
        gross_margin: "Gross margin",
        net_margin: "Net margin",
        ebitda_margin: "EBITDA margin",
        opex_to_revenue: "Opex / revenue",
      },
      positions: {
        bottom_25: "Bottom quartile (below P25)",
        p25_p50: "Between P25 and P50",
        p50_p75: "Between P50 and P75",
        top_25: "Top quartile (P75 and above)",
      },
      noData: "No data",
      company: "Company",
    },
    loadError: "Data could not be loaded",
    title: "Analytics & Benchmark",
    subtitle: "TCMB macro indicators and sector comparison",
    refresh: "Refresh",
    errorTitle: "Error",
    emptyTitle: "Analysis Pending",
    emptyBody: "The benchmark analysis will appear once financial data has been uploaded.",
    info:
      "TCMB macro data updates daily. The benchmark comparison measures your financial indicators against the Turkish sector average. P25/P50/P75 = 25/50/75 percentiles.",
  },
  commandCenter: {
    title: "Executive Command Center",
    subtitle: "Multi-role management OS — depth follows your data.",
    generateDeck: "Generate board deck",
    conflicts: "Open conflicts",
    turkeyPackHint: "Turkey pack enabled",
    deckNoJob: "No active CFO job - run upload/analysis first.",
    deckGenerated: "Board deck generated - view it on the CEO page.",
    deckSynthesis: "CEO synthesis triggered.",
    deckFailed: "Could not create board deck",
    relNow: "just now",
    relMins: "{n}m ago",
    relHours: "{n}h ago",
    relDays: "{n}d ago",
    nodeRunning: "running",
    nodeWaiting: "waiting",
    pipelineRunning: "{n} running",
    pipelineDone: "{done} / {total} complete",
    domainAnalyses: "Domain Analyses",
    ceoSynthesis: "CEO Synthesis",
    deckReady: "Board deck ready",
    pdfError: "PDF could not be downloaded. Run an analysis first.",
    pdfAria: "Download Board Deck PDF",
    pdfDownloading: "Downloading",
    pdfDownload: "Download Board Deck",
  },
  billing: {
    title: "Choose your plan",
    subtitle: "Plans differ by the monthly file-upload allowance. The weekly screens are the same on every plan.",
    monthly: "Monthly",
    yearly: "Yearly",
    currentPlan: "Current plan",
    selectPlan: "Select plan",
    redirecting: "Redirecting…",
    managePortal: "Manage subscription",
    perMonth: "/mo",
    perYear: "/yr",
    yourPlan: "Your plan: {plan}",
    uploadsLine: "File uploads per month: {n}",
    noCheckout: "Online payment is not open at the moment; the plan cannot be changed on this screen. This page only shows your current plan and upload allowance.",
    contactLine: "To change your plan, write to us: {contact}",
    askInviter: "To change your plan, contact the person who invited you.",
  },
  musavirPaketi: {
    title: "Month-end package for your accountant",
    subtitle: "One Excel workbook of what an accountant asks for every month: bank movements, receivables and payables as of the month end, cheques and notes, the month's deadlines and, first of all, what Tiphys could not determine. Figures are as recorded in Tiphys; nothing is e-mailed from here.",
    monthLabel: "Month",
    chooseMonth: "Choose a month",
    preview: "Preview the package",
    previewing: "Preparing the preview…",
    download: "Download the Excel workbook",
    downloading: "Preparing the file…",
    previewError: "The package could not be prepared.",
    downloadError: "The file could not be downloaded.",
    sheetsTitle: "What the workbook holds",
    rowsCount: "{n} rows",
    noRows: "No rows",
    gapsTitle: "What is missing, and questions for your accountant",
    gapsNone: "Tiphys knows of no gap for this month. That does not mean nothing is missing, only that no gap is visible to it.",
    gapsHint: "The same list is the second sheet of the workbook.",
    count: "Count",
    askLabel: "To ask or do",
    sheetLabel: "Sheet",
    monthClosed: "This month has been closed by the accountant.",
    monthOpen: "This month has not been closed.",
    notSent: "The workbook is only downloaded; nothing is sent to your accountant from here.",
  },
  periodLock: {
    title: "Closed months",
    subtitle: "A closed month's ledger does not change. Anything that belongs to it but arrives later is booked in the first open month, marked with the closed month.",
    none: "No month has been closed yet.",
    closedLabel: "Closed",
    chooseLabel: "Close month",
    choose: "Choose a month",
    close: "Close",
    confirm: "Close {donem}? Its ledger will not change after this; late items go to the first open month.",
    loadError: "Closed months could not be loaded.",
    closeError: "The month could not be closed.",
  },
  roleGate: {
    redirected: "The page you asked for is not open to your role, so you were taken to the weekly screen.",
    noUpload: "Read-only access cannot upload files. Uploads are done by the owner, an administrator, the CFO, the accountant or an analyst.",
    needContribute: "Viewers can't do this; an analyst role or above is needed",
    needWrite: "This needs editing rights (viewer and analyst are read-only)",
    needDecide: "This needs administrator rights",
    forbidden: "Your role is not allowed to do this.",
    loadFailed: "This section could not be loaded.",
    noSection: "You do not have permission to see this section.",
    backToWeek: "Back to the week",
    noSectionRole: "You do not have permission to see this section — your role: {role}",
    accountantAct: {
      accountant: "",
      ownBooks: "",
      accountantExists: "Your accountant does this",
      noRole: "This is the accountant's to do (or, with no accountant, the owner's, admin's or CFO's)",
    },
    closePeriod: {
      accountant: "You are this company's accountant: closing the month is yours.",
      ownBooks: "This company has no accountant on Tiphys, so the owner, admin or CFO closes the month.",
      accountantExists: "Your accountant closes the month",
      noRole: "Closing the month is the accountant's (or, with no accountant, the owner's, admin's or CFO's)",
    },
    needProposeAccountant: "Changing a payment date is the company's commercial decision: the accountant advises, the company proposes and the owner decides.",
  },
  accountantAccess: {
    title: "Invite your accountant",
    intro: "Let your accountant see the weekly picture, read-only. The invitation goes by e-mail and is valid for 7 days.",
    emailLabel: "Your accountant's e-mail address",
    emailPlaceholder: "accountant@firm.com",
    seesTitle: "What they will see",
    seesCash: "Your cash position",
    seesWeek: "This week's work",
    seesMoney: "What is payable and receivable, with the counterparty's name and amount",
    seesBulletin: "The weekly briefing",
    cannotTitle: "What they cannot do",
    cannotChange: "Change anything",
    cannotApprove: "Approve anything",
    cannotUpload: "Upload files",
    cannotMonthEnd: "Use the month-end package (that screen is for the accountant role)",
    removable: "You can remove their access at any time.",
    confirmLabel: "I have read the above and I agree that my accountant may see this information.",
    send: "Send invitation",
    sending: "Sending…",
    sent: "A read-only invitation to {email} has been queued.",
    failed: "The invitation could not be sent.",
    membersTitle: "People with read-only access ({count})",
    membersEmpty: "No one has read-only access yet.",
    removeAccess: "Remove access",
    removeAria: "Remove access for {name}",
    removeConfirm: "{name} will no longer see this company's information. Remove access?",
    removeFailed: "Access could not be removed.",
    readOnlyNotice: "Read-only access: you can see everything here and change nothing.",
  },
  smmmCalendar: {
    title: "Upcoming deadlines",
    subtitle: "Statutory deadlines of every client for the next 45 days, nearest first. An amount appears only when that client has paid the tax from its bank before.",
    unverified: "Some dates in this list are not verified in an official source (rows marked below): have the accountant confirm them. Extensions GİB announces for a single period are not known here.",
    appliesUnknown: "We do not know whether each declaration applies to a client: the client profile does not say. Confirm with the client.",
    ruleVerified: "verified in an official source: {source}, {date}",
    ruleUnverified: "not verified: have it confirmed",
    empty: "No deadlines in the next 45 days, or no clients yet.",
    noHistory: "No past payment",
    loadError: "The deadlines could not be loaded.",
  },
  learnedRules: {
    title: "What the agent learned from you",
    subtitle: "Accounts you corrected the same description to. Two consistent corrections make a rule; a rule only suggests the account, the entry still waits for you.",
    empty: "Nothing learned yet. When you correct the same description to the same account twice, it appears here.",
    inForce: "In force",
    notYet: "Not yet a rule",
    times: "{count} corrections",
    delete: "Remove",
    deleteAria: "Remove the rule for {name}",
    confirm: "Remove this learned rule? The agent will classify this description by its usual rules again.",
    loadError: "Learned rules could not be loaded.",
    deleteError: "The rule could not be removed.",
  },
  decisionGuards: {
    untitledCompany: "Unnamed company",
    reasonNotGiven: "No reason given",
    reject: {
      title: "Reject this action",
      hint: "Write why if you like. If you do not, the record shows \"No reason given\"; nothing is written in your name.",
      reasonLabel: "Reason (optional)",
      confirm: "Yes, reject",
      cancel: "Cancel",
      failed: "The action could not be rejected.",
    },
    currencyChange: {
      title: "You are about to change the company currency",
      body: "If you change the currency from {from} to {to}, {rows} ledger rows fall outside the {to} totals.",
      bodyUnchosen: "You have not chosen the company currency yet; the ledger holds only {from} rows, so totals show {from}. If you choose {to}, {rows} ledger rows fall outside the {to} totals.",
      kept: "Those rows are not converted and their labels do not change: they are shown on their own line in their own currency.",
      noRate: "No exchange rate is applied; the amounts stay the same, only the total they belong to changes. The radar, the briefing and the profit and loss are recalculated on this new reading.",
      undo: "You can choose the old currency again to go back; that change is recorded as a decision too.",
      confirm: "I understand, change it",
      cancel: "Cancel",
      checkFailed: "The effect of the currency change could not be checked; nothing was changed.",
    },
  },
  orgSwitcher: {
    trigger: "Switch company",
    menuLabel: "Company you are working in",
    heading: "The company you are working in now",
    pick: "Select company",
    failed: "Could not switch company.",
    roles: {
      smmm: "Accountant",
      owner: "Owner",
      admin: "Admin",
      cfo: "CFO",
      analyst: "Analyst",
      viewer: "Viewer",
    },
  },
  upload: {
    title: "Upload financial data",
    subtitle: "{formats} — analyzed by the CFO pipeline.",
    sampleStatements: {
      title: "Download sample statements",
      body: "If you would rather not upload your own data, download the two bank statements of the fictitious \"Örnek Ticaret A.Ş.\" and drop them below (upload each one separately). They contain no real person or company data; some rows are deliberately incomplete (blocked-amount lines with an empty balance column, a refund of 0.00); the system reads them but keeps them out of the balance chain, holds them and asks you about them on the \"Pending items\" screen. These files are dated samples (period ends 30 Nov 2026): once that is old, the cash radar labels the balance as last known. The statements in a demo session are regenerated relative to the run date.",
      tl: "TL account statement (CSV)",
      usd: "USD account statement (CSV)",
    },
    modeTabs: {
      aria: "Upload mode",
      single: "Single upload",
      batch: "Batch upload",
    },
    clientBanner: {
      fileFor: "This file will be uploaded for {client}.",
      selectedClient: "the selected client",
      change: "Change",
    },
    dropzone: {
      aria: "Click or drop a CSV file",
      analyzing: "Analyzing…",
      hint: "Drag a CSV file here or click",
      sources: "Logo Tiger · Parasut · Akbank · Garanti · GIB e-Invoice XML · Generic CSV/Excel",
      limits: "Max {size} MB · {formats}",
      unsupported: "\"{name}\" was not uploaded: this file type is not accepted. Accepted formats: {formats}.",
    },
    error: {
      processFailed: "The file could not be processed",
      serverError: "An unexpected error occurred. Please try again shortly; if it keeps happening, write to us.",
      uploadFailed: "Upload failed",
      formatsLabel: "Supported formats:",
      maxSizeLabel: "Maximum size:",
      supportedExports:
        "Logo Tiger, Parasut, Akbank, Garanti, Ziraat and Is Bankasi exports are supported",
      retryAsCsv: "If the problem persists, save the file as CSV and try again",
    },
    health: {
      excellent: "Excellent",
      good: "Good",
      fair: "Fair",
      poor: "Weak",
      critical: "Critical",
    },
    issues: {
      errors: "errors",
      warnings: "warnings",
      infos: "info",
      showLess: "Show less",
      showMore: "show more",
    },
    mapping: {
      heading: "Column mapping",
      hint: "Match columns to system fields",
      confirm: "Confirm mapping & upload",
      needDateAmount: "Match the date and amount columns to continue.",
      nullShare: "{pct}% empty · ",
      fields: {
        none: "— no mapping —",
        date: "Date (required)",
        amount: "Amount (required)",
        description: "Description",
        category: "Category",
        reference: "Reference no",
      },
    },
    review: {
      regionAria: "Data quality report",
      encodingOk: "Letters were read without problems",
      encodingOther: "Letters were read; saving the file as UTF-8 is safer",
      encodingTitle: "Character encoding: {value}",
      delimiter: "Delimiter",
      differentFile: "Choose a different file",
      uploadAnyway: "Upload anyway",
    },
    uploading: {
      heading: "Uploading…",
      body: "AI agents are preparing",
    },
    done: {
      heading: "Upload complete!",
      body: "The AI agents started the analysis. Redirecting to the dashboard…",
      goTo: "Go now",
    },
  },
  csvInput: {
    placeholder: "Paste CSV data or upload a file…",
    sampleData: "Sample data",
    hide: "Hide",
    edit: "Edit",
    chooseFile: "{label} — select file",
    dropAria: "{label} — upload or drag & drop file",
    dataLoaded: "Data loaded",
    lineCount: "{count} lines",
    clickToEdit: "Click to change or",
    editWord: "edit",
    clearData: "Clear data",
    dropHint: "Drag & drop a CSV file or click",
    dropHintActive: "Drop it!",
    maxFile: "Max 5 MB",
    closeEditor: "Close editor",
  },
  empty: {
    noRoleData: "No live agent results yet. Upload data or run an analysis.",
    enableDemo: "Demo mode can show sample data when enabled.",
    hydration: "Loading the last analysis…",
  },
  roleDashboards: {
    ceo: {
      title: "CEO decision board",
      description: "Company priorities, progress against goals, and issues requiring executive decisions.",
      sections: { crossDomainRiskTimeline: "Cross-Domain Risk Timeline" },
      swot: {
        title: "SWOT analysis",
        emptyTitle: "No SWOT analysis yet",
        emptyHint: "A SWOT is built from the figures of a completed CFO analysis: run the CFO analysis first.",
        readyHint: "Press “Create SWOT” to build one from the figures of the active CFO analysis.",
        create: "Create SWOT",
        refresh: "Refresh",
        basis: "Built from the CFO analysis figures only; technology, marketing, HR and operations were not assessed.",
        noFigures: "This analysis has no profit and loss figures to build a SWOT from.",
        noItems: "No SWOT item came out of this analysis's figures.",
        failed: "The SWOT could not be created.",
        judged: "Assessed in this CEO analysis: {items}.",
        notJudged: "Not assessed: {items}.",
        domainNames: { cfo: "Finance", cto: "Technology", cmo: "Marketing", chro: "HR", coo: "Operations", risk: "Risk", compliance: "Compliance" },
      },
      body: {
        risk: "risk",
        currentCompanyContext: "Up-to-date company context",
        newAnalysis: "New CEO analysis",
        analysisInputs: "Analysis inputs",
        companyName: "Company",
        period: "Period",
        preparingAnalysis: "Preparing analysis...",
        summarizeFromCfo: "Summarize from CFO analysis",
        runAnalysis: "Start CEO analysis",
        noCfoInputHint:
          "Run the CFO analysis first — the CEO pipeline needs financial or tech data.",
        okrScorecard: {
          title: "OKR weighted scorecard",
          companyScore: "Company score",
          weight: "Weight",
          score: "Score",
          weightedScore: "Weighted score",
          averageScore: "Average score",
          weightedAverage: "Weighted average",
          measuredCount: "{measured} of {total} objectives measured",
        },
        okrNoData:
          "No data: {items}. These results were not measured.",
        refreshingSummary: "Refreshing summary...",
        refreshExecutiveSummary: "Refresh executive summary",
        okrMeasured: "Objectives measured: {measured}/{total}. No data for: {items}",
        okrNoScore: "OKR score: No data. No objective was measured.",
        emptyState:
          "No live CEO results yet. Upload data and complete a CFO run, or synthesize from an active CFO job. Sample CSV paste has been removed from the default path.",
        synthesisFailed: "Synthesis failed",
        notStored: {
          no_company: "This analysis was not saved: your account has no company. It will be gone when you reload the page.",
          read_only: "This analysis was not saved: your role is read-only. It will be gone when you reload the page.",
          held_for_review: "This analysis is waiting for review. It becomes the company's summary once it is approved.",
          failed: "This analysis could not be saved. It will be gone when you reload the page.",
        },
        unknownError: "Unknown error",
        downloadBoardDeckPdf: "Download board deck PDF",
        downloadOnePagerPdf: "Download one-pager PDF",
        downloading: "Downloading...",
      },
    },
    cto: {
      title: "Technology & engineering",
      description: "Infrastructure costs, technical debt, incident response, and team delivery pace.",
      sections: {
        infrastructureCost: "Infrastructure Cost",
        technicalDebt: "Technical Debt",
        incidentReliability: "Incident & Reliability",
        engineeringVelocity: "Engineering Velocity",
      },
      body: {
        totalSpend: "Total Spend",
        estWaste: "Est. Waste",
        wasteAssumption: "Amounts are totals over every month in the bill. Waste is an estimate; assumption: 60% of test and development environment costs can be cut.",
        momChange: "MoM Change",
        drivers: "Drivers",
        services: "services",
        topCostDrivers: "TOP COST DRIVERS",
        debtScore: "Debt Score",
        commits: "Commits",
        contributors: "Contributors",
        churnRate: "Churn Rate",
        hotspotFiles: "HOTSPOT FILES",
        changes: "changes",
        busFactorRisk: "Bus factor risk",
        total: "Total",
        slaBreaches: "SLA Breaches",
        trend: "Trend",
        trendingUp: "Trending up",
        trendingDown: "Trending down",
        stable: "Stable",
        notEnoughSprints: "Not enough sprints ({count}/{min})",
        trendNoData: "No data",
        avgVelocity: "Avg Velocity",
        predictability: "Predictability",
        carryover: "Carryover",
        pts: "pts",
        sprintCompletionRate: "SPRINT COMPLETION RATE",
        inputFields: {
          cloudBillingCsv: "Cloud cost CSV",
          gitLog: "Git logs",
          incidentCsv: "Incident CSV",
          sprintCsv: "Sprint CSV",
        },
        formHint:
          "Paste at least one data source. All fields are optional — agents skip missing inputs.",
        fillWithSample: "Fill with sample data",
        analyzing: "Analyzing…",
        runAnalysis: "Run CTO Analysis",
        healthScoreHeading: "Technology health score",
        missingInputs: "Calculated with missing data. Not measured: {items}.",
        missingInputNames: { infra: "cloud cost", infra_mom: "month-over-month cloud cost", tech_debt: "technical debt", incidents: "incidents", mttr: "time to resolve incidents", velocity: "sprint velocity", velocity_trend: "velocity trend" },
        healthLabels: {
          good: "Good",
          watch: "Needs monitoring",
          risky: "Risky",
          critical: "Critical",
        },
        noData: "No data found. Check the input format.",
        startHeading: "Start CTO Analysis",
        newAnalysis: "← New analysis",
      },
    },
    cmo: {
      title: "Marketing performance",
      description: "Campaign returns, acquisition cost, funnel conversion, and customer retention.",
      sections: {
        campaignPerformance: "Campaign Performance",
        leadFunnel: "Lead Funnel",
        retentionLtv: "Customer Retention & LTV",
      },
      body: {
        overallRoas: "Overall ROAS",
        roasHelp: "Revenue generated per unit of campaign spend",
        avgAcquisitionCost: "Average acquisition cost",
        cacHelp: "Cost per acquired customer",
        totalSpend: "Total spend",
        attributedRevenue: "Attributed revenue",
        conversions: "Conversions",
        byChannel: "By channel",
        topCampaigns: "Top campaigns",
        campaignsNeedingReview: "Campaigns needing review",
        spend: "spend",
        funnelLeads: "Leads",
        funnelMqls: "MQLs",
        funnelSqls: "SQLs",
        funnelWon: "Won",
        conversion: "conversion",
        overallConversion: "Overall Conversion",
        avgSalesCycle: "Avg Sales Cycle",
        days: "days",
        bottleneckStage: "Bottleneck Stage",
        bySource: "By Source",
        sourceSummary: "{leads} leads → {won} won ({rate})",
        retention30d: "30-Day Retention",
        retention90d: "90-Day Retention",
        monthlyChurn: "Monthly Churn",
        avgLtv: "Avg LTV",
        ltvCacRatio: "LTV:CAC Ratio",
        retentionTrend: "Retention Trend",
        cohortsAnalyzed: "Cohorts Analyzed",
        bestCohort: "Best Cohort",
        worstCohort: "Worst Cohort",
        retention: "retention",
        trendImproving: "Improving",
        trendDeclining: "Declining",
        trendStable: "Stable",
        cmoSummary: "CMO Summary",
        marketingHealth: "Marketing Health",
        growthEfficiency: "Growth Efficiency",
        topRisks: "Top Risks",
        quickWins: "Quick Wins",
        effortLabel: "Effort:",
        companyName: "Company Name",
        period: "Period",
        campaignCsvLabel: "Campaign CSV (Google Ads / Meta Ads)",
        funnelCsvLabel: "Funnel CSV (HubSpot / Salesforce)",
        cohortCsvLabel: "Cohort CSV (Mixpanel / Amplitude)",
        validationError: "At least one data source is required.",
        analyzing: "Analyzing...",
        runAnalysis: "Run CMO Analysis",
        csvPasteHeading: "Run by pasting CSV",
        pipelineError: "Pipeline error:",
      },
    },
    chro: {
      title: "People & organization",
      description: "Workforce structure, attrition risk, and compensation alignment in one view.",
      sections: {
        headcountOverview: "Headcount Overview",
        attritionAnalysis: "Attrition Analysis",
        compensationAnalysis: "Compensation Analysis",
        hrHealthSummary: "HR Health Summary",
      },
      body: {
        totalHeadcount: "Total Headcount",
        totalFte: "Total FTE",
        recentHires: "Hired (last 12 months)",
        avgTenure: "Avg Tenure",
        yrs: "yrs",
        netChange: "Net change (hires − departures):",
        byDepartment: "By Department",
        avg: "avg",
        noAlerts: "No alerts.",
        totalAttritions: "Total Attritions",
        voluntary: "Voluntary",
        earlyRate: "Early Departures (<6 mo)",
        unknownTenure: "Length of service unknown for {count} of those who left; they are not in the early-departure rate.",
        attritionCost: "Attrition Cost (estimate)",
        attritionCostAssumption: "Attrition cost is an estimate — assumption: 75,000 TRY per person.",
        topDepartureReasons: "Top Departure Reasons",
        totalPayroll: "Total Payroll",
        avgSalary: "Avg Salary",
        equityBurn: "Equity Burn",
        benefitsCost: "Benefits Cost",
        belowMarket: "Below Market:",
        aboveMarket: "Above Market:",
        byLevel: "By Level",
        employees: "employees",
        employeeOne: "employee",
        hrScore: "HR Score",
        topHrRisks: "Top HR Risks",
        scoreScaleNote:
          "Components are scored against their own criteria; the overall score is their weighted roll-up.",
        quickWins: "Quick Wins",
        effort: "effort",
        effortLevel: { low: "low", medium: "medium", high: "high" },
        validationError: "All three CSV inputs (headcount, attrition, compensation) are required.",
        unknownError: "Unknown error",
        csvManualHeading: "Manual analysis via CSV",
        companyName: "Company Name",
        period: "Period",
        headcountCsvLabel: "Headcount CSV",
        attritionCsvLabel: "Attrition CSV",
        compensationCsvLabel: "Compensation CSV",
        analyzing: "Analyzing...",
        runAnalysis: "Run CHRO Analysis",
        pipelineError: "Pipeline error:",
      },
    },
    coo: {
      title: "Operational performance",
      description: "Track process bottlenecks, delivery times, and service-level risks.",
      sections: {
        bottlenecks: "Process Bottlenecks (Throughput vs Cycle Time)",
        tocAnalysis: "Theory of Constraints (ToC) Analysis",
        overdueTickets: "Overdue Tickets",
        atRiskTickets: "At-Risk Tickets",
      },
      body: {
        cycleTimeAxis: "Cycle Time (days)",
        throughputAxis: "Throughput (items/day)",
        bottlenecksSeries: "Bottlenecks",
        constraintLabels: {
          resource: "Human Resources",
          policy: "Policy",
          market: "Market",
          material: "Material",
        },
        impactScore: "Impact Score",
        overdueTicketsLine: "{overdue} / {total} open tickets are past their due date",
        trendExplanation:
          "A trend needs ticket lists from multiple periods; no trend is drawn from a single upload.",
        colTicket: "Ticket",
        colTitle: "Title",
        colAssigned: "Assigned",
        colRemainingHours: "Hours Left",
        colUrgency: "Urgency",
        colPriority: "Priority",
        timeExpired: "Time expired",
        near: "due soon",
        watching: "monitoring",
        validationError: "At least one data source (processes or SLA CSV) is required.",
        csvManualHeading: "Manual analysis via CSV",
        companyName: "Company Name",
        period: "Period",
        processesCsvLabel: "Processes CSV",
        slaCsvLabel: "SLA / Tickets CSV",
        analyzing: "Analyzing...",
        runAnalysis: "Run COO Analysis",
        noResults: "No process or SLA results were found for this analysis.",
        errorPrefix: "Error:",
        tocDefault: "Identify the constraint and increase capacity",
      },
    },
    cfo: {
      title: "CFO overview",
      description: "Financial performance, cash position, and priority items.",
      sections: {
        pnlSummary: "P&L summary",
        cashFlow: "Cash flow",
        forecast: "12-month forecast",
        opex: "Expense breakdown",
        reports: "Reports",
        alerts: "Alerts",
        related: "Related analyses",
      },
      body: {
        pnlSubtitle: "Revenue, cost, and profit analysis",
        revenue: "Revenue",
        grossProfit: "Gross profit",
        ebitda: "EBITDA",
        netProfit: "Net profit",
        totalCogs: "Total COGS",
        margin: "{margin} margin",
        cfoComment: "CFO comment",
        noExpenseData: "No expense data",
        amount: "Amount",
        cashFlowSubtitle: "Monthly cash in/out analysis",
        netChange: "Net change",
        operating: "Operating",
        investing: "Investing",
        financing: "Financing",
        monthlyCashMovement: "Monthly cash movement",
        chartLegendAria: "Chart legend",
        inflow: "Inflow",
        outflow: "Outflow",
        forecastSubtitle: "Scenario-based 12-month net cash. The runway is not derived from a scenario: the company's single measurement is in the box above.",
        colScenario: "Scenario",
        colNet12: "12-month net",
        colAssumption: "Assumption",
        netNotComputed: "Not calculated",
        forecastNotComputed: "The 12-month forecast was not calculated: no verified complete month was found. Missing data: a bank statement or at least one complete month of transactions.",
        pnlNotComputed: "The income statement was not calculated: there are no income or expense rows in the main currency. Missing data: income and expense transactions.",
        cashflowNotComputed: "Cash flow was not calculated: there is no cash movement (an invoice is not cash). Missing data: a bank statement or payment and collection records.",
        companyCashTitle: "The company's cash",
        companyCashNote: "Read from all the bank statements you uploaded and the ledger; the same source as the Cash Radar.",
        companyCashLink: "Open the Cash Radar",
        fileScope: "The tables below cover only this file: {file}. For the whole company's cash, see the box above and the Cash Radar.",
        reportsEmpty: "No reports yet. Reports appear here once the analysis finishes.",
        reportsSubtitle: "Downloadable Excel / PDF reports",
        download: "Download",
        downloadAria: "Download {title}",
        showAll: "All",
        alertsSubtitle: "Items that need priority action",
        alertsLoadFailed: "Alerts could not be loaded; this does not mean there are none. Reload the page and try again.",
        loadingAria: "Loading CFO data",
        emptyHeading: "Data needed for a CFO analysis",
        emptyBody:
          "Upload a bank statement, invoice CSV, or Excel file — AI CFO prepares your analysis in seconds.",
        uploadData: "Upload data",
        lastAnalysis: "Last analysis {date}",
        transactionCount: "{count} transactions",
        pnlDetail: "P&L detail",
        cashFlowLink: "Cash flow",
        opexSubtitle: "Operating expenses by category",
        related: {
          forecast: "Forecast",
          budget: "Budget",
          anomalies: "Anomalies",
          tax: "Tax",
          whatIf: "What-If",
          comparison: "Comparison",
          ceo: "CEO summary",
          risk: "Risk",
        },
      },
    },
  },
  decisionBrief: {
    title: "Decision Brief",
    empty: "No decision brief yet. Run a CFO analysis or rebuild the semantic model.",
    rebuild: "Rebuild brief",
    rebuildAria: "Rebuild decision brief",
    reportingPeriod: "Reporting period",
    vsPrior: "vs prior period",
    awaitingReview: "Awaiting review",
    cleared: "Cleared",
    approve: "Approve brief",
    approving: "Approving…",
    findings: "Findings",
    confidence: "conf",
    recommendation: "Recommendation",
    whatIf: "What-if options",
    runSimulation: "Run simulation →",
    conflicts: "{count} pair(s) of figures in this summary do not match; see the section below.",
    gateHeld: "Some findings are not certain enough; a person needs to review them before you decide.",
    domains: {
      finance: "Finance",
      growth: "Growth",
      people: "People",
      risk: "Risk",
      governance: "Governance",
      general: "General",
      ceo: "CEO",
    },
  },
  pnl: {
    title: "P&L statement",
    subtitle: "Profit & loss breakdown with operating expense detail",
    singleFile: "These figures are the result of the file \"{file}\" only. They are not the company total.",
    singleFileUnnamed: "These figures are the result of one uploaded file only. They are not the company total.",
    coverage: {
      scopeFile: "This statement is one calculation over the whole uploaded file; a period cannot be chosen.",
      scopeLedger: "This statement is the company ledger read for the period below; a period cannot be chosen on this page.",
      covers: "Period covered, by dated records: {period}",
      monthsWithData: "{n} of {span} months hold dated records",
      noMovement: "{k} months with no movement (the statement covers them).",
      gaps: "{missing} months in the range hold no records that enter the figures; they are missing, not zero.",
      unknown: "The period this statement covers could not be read from its records; it is not known.",
    },
    kpi: {
      revenue: "Revenue",
      totalIncome: "Total income",
      grossProfit: "Gross profit",
      ebitda: "EBITDA",
      netIncome: "Net income",
      margin: "{margin} margin",
    },
    waterfall: {
      heading: "P&L waterfall",
      flow: "Revenue → COGS → OpEx → Net income",
      amount: "Amount",
      revenue: "Revenue",
      cogs: "COGS",
      netIncome: "Net income",
    },
    opex: {
      heading: "Operating expenses breakdown",
      total: "Total: {amount} · {count} categories",
      amount: "Amount",
      labels: {
        salary: "Salaries & wages",
        rent: "Rent",
        utilities: "Utilities",
        marketing: "Marketing",
        technology: "Technology",
        other_expense: "Other expense",
      },
    },
    statement: {
      heading: "Profit & loss statement",
      subtitle: "Full income statement breakdown",
      aria: "P&L statement",
      colLine: "Line item",
      colAmount: "Amount",
      revenue: "Revenue",
      cogs: "Cost of goods sold (COGS)",
      grossProfit: "Gross profit",
      grossMargin: "Gross margin",
      operatingExpenses: "Operating expenses",
      totalOpex: "Total OpEx",
      ebitda: "EBITDA",
      ebitdaMargin: "EBITDA margin",
      netIncome: "Net income",
      netMargin: "Net margin",
      cfoCommentary: "CFO commentary",
    },
    empty: {
      heading: "No P&L data",
      body: "Upload a financial document and run an analysis to see the P&L statement.",
      cta: "Upload document",
    },
    benchmark: {
      title: "Sector comparison",
      subtitle: "Compare against a sector assumption (sample values, source not verified)",
      sector: "Sector:",
      refresh: "Refresh",
      refreshing: "Refreshing…",
      loading: "Loading benchmark data…",
      median: "Median",
      vsMedian: "vs median",
      recommendation: "→ Recommendation:",
      source: "Source not verified: sample assumptions · {sector}",
      percentile: {
        top25: "Top 25%",
        p50p75: "50–75%",
        p25p50: "25–50%",
        bottom25: "Bottom 25%",
      },
      sectors: {
        default: "Overall average",
        retail: "Retail",
        manufacturing: "Manufacturing",
        technology: "Technology / Software",
        construction: "Construction / Real estate",
        services: "Services",
        food_beverage: "Food & beverage",
        logistics: "Logistics",
      },
      metrics: {
        gross_margin: "Gross margin",
        net_margin: "Net margin",
        ebitda_margin: "EBITDA margin",
        opex_to_revenue: "OpEx / revenue",
      },
    },
  },
  cashflow: {
    title: "Cash flow statement",
    metrics: {
      operating: "Operating",
      investing: "Investing",
      financing: "Financing",
      netChange: "Net change",
    },
    monthly: {
      heading: "Monthly cash flow",
      subtitle: "Cash in vs. out per month",
      empty: "No monthly data available",
      seriesIn: "Cash in",
      seriesOut: "Cash out",
    },
    net: {
      heading: "Monthly net cash flow",
      subtitle: "Positive = surplus · Negative = deficit",
      series: "Net",
    },
    table: {
      aria: "Monthly cash flow",
      colMonth: "Month",
      colIn: "Cash in",
      colOut: "Cash out",
      colNet: "Net",
      colFlow: "Flow",
      colBalance: "Running balance",
      projected: "proj",
      breakdown: "Monthly breakdown",
      total: "Total",
    },
    empty: {
      heading: "No cash flow data",
      body: "Upload a financial document and run an analysis to see cash flow details.",
      cta: "Upload document",
    },
  },
  baglan: {
    title: "Connect my data",
    subtitle:
      "Drop the files you exported from the program you already use (accounting, banking, payroll, ads). The system reads them from their columns; you do not need to rename anything.",
    areas: {
      cfo: "Finance",
      cto: "Technology",
      chro: "Human Resources",
      cmo: "Marketing",
      coo: "Operations",
      risk: "Risk",
      audit: "Internal Audit",
      compliance: "Compliance",
    },
    dropzone: {
      aria: "Drop a file or choose one",
      reading: "Reading files…",
      hint: "Drop files here, or click to choose",
      formats: "Excel (.xlsx), CSV, PDF, e-Invoice / e-Archive XML · you can drop several files together · up to 10 files. Legacy .xls and MT940 (.sta, .mt940) statements are read too.",
    },
    uploadFailed: "The files could not be sent.",
    linkedPages: "Data added to:",
    help: {
      title: "What can I connect?",
      body: "Start with a bank statement or an accounting file; the other files are linked to it.",
      otherKinds: "Other file kinds",
      otherKindsNote: "These only feed the screens in the Experimental menu; they are not part of the weekly summary or the cash route.",
    },
    records: "{count} records",
    goToPage: "Go to page →",
    resultReading: "The file is being read; the row counts appear here when ready.",
    resultFailed: "The file could not be processed; no row went into any total. You can see its status in the documents list and upload it again.",
    resultNoCounts: "The file was processed; row counts cannot be shown for this file. Details are in the documents list.",
    resultHeldLink: "Go to the rows waiting for your decision →",
    resultQuestionLink: "Go to approvals →",
    columnsRead: "Which columns were read",
    thisFile: "This file:",
    choose: "Choose…",
    addAsThisType: "Add as this type",
    email: {
      title: "Send automatically by email",
      fetchFailed: "Could not fetch the address.",
      copyFailed: "Could not copy; select the address and copy it yourself.",
      refreshFailed: "The address could not be refreshed.",
      copyAria: "Copy address",
      refreshAddress: "Refresh address",
      refreshConfirm: "Mail sent to the old address will no longer be received. Are you sure?",
      refresh: "Refresh",
      cancel: "Cancel",
      inboxTitle: "Incoming emails",
      inboxEmpty: "No email has arrived yet.",
      noSubject: "(no subject)",
      open: "open",
      statuses: {
        eklendi: "added",
        onceden_alindi: "already received",
        secim_gerekli: "type must be chosen",
        taninmadi: "not recognised",
        reddedildi: "rejected",
        finansal_dosya_gerekli: "statement needed first",
        ek_yok: "no attachment",
      },
    },
    eyebrow: "Everything the route is fed by",
    onizleme: {
      "title": "Check before uploading",
      "intro": "Nothing has been saved yet. See what we read from the file below and confirm if it is right. Rows we are unsure of are not counted; they are set aside as held records.",
      "confirm": "Confirm and upload",
      "confirming": "Uploading…",
      "cancel": "Cancel",
      "cannotConfirm": "Some rows could not be accounted for, so this file cannot be confirmed. Check the file and try again.",
      "stale": "The file seems to have changed since the preview; please drop it again.",
      "formatTitle": "File format",
      "formatTypes": {
        "xlsx": "Excel (.xlsx)",
        "xls": "Legacy Excel (.xls)",
        "xls_metin": "Legacy Excel (.xls, a table saved as text)",
        "csv": "CSV",
        "txt": "Text file",
        "mt940": "MT940 statement",
        "other": "File",
      },
      "encodingOk": "Letters were read without problems",
      "encodingBad": "Some letters could not be read; they can be read once the file is saved as UTF-8",
      "encodingTitle": "Character encoding: {value}",
      "delimiter": "Delimiter: {value}",
      "delimiters": {
        ";": "semicolon",
        ",": "comma",
        "\t": "tab",
        "|": "vertical bar",
      },
      "sheet": "Sheet: {value}",
      "sheets": "{count} sheets; all were read.",
      "headerRow": "Header row: row {value}",
      "statements": "{count} statements",
      "hiddenSheets": "Hidden sheet(s) not read: {value}",
      "columnsTitle": "How the columns were understood",
      "columnKept": "Not recognised, kept as they are: {value}",
      "fields": {
        "tarih": "Date",
        "açıklama": "Description",
        "borç": "Debit",
        "alacak": "Credit",
        "bakiye": "Balance",
        "tutar": "Amount",
        "giriş": "Money in",
        "çıkış": "Money out",
        "para birimi": "Currency",
        "hesap": "Account",
        "cari": "Counterparty",
        "vade": "Due date",
        "fatura no": "Invoice no",
        "kalan": "Remaining amount",
        "tür": "Type (direction)",
        "tip": "Type (direction)",
      },
      "countsTitle": "Row counts",
      "counts": {
        "read": "Rows read",
        "accepted": "Accepted",
        "waiting": "Held (needs your decision)",
        "duplicate": "Already uploaded before",
        "fresh": "New to be added",
        "unaccounted": "Not accounted for",
        "possible": "May be the same transaction (your decision)",
        "mayBeBefore": "May have been uploaded before (your decision)",
      },
      "skippedTitle": "Skipped rows and why",
      "skipped": {
        "bos": "{count} blank rows",
        "baslik_tekrari": "{count} repeated header rows",
        "ozet_satiri": "{count} total/summary rows (not movements)",
        "gecis_kapanis_kaydi": "{count} carry-over/closing entries",
        "baska_sayfanin_tekrari": "{count} rows because they repeat another sheet",
      },
      "skippedExamples": "e.g. {value}",
      "waitingTitle": "Held rows",
      "countsNote": "Accepted rows enter the totals one of two ways: when the upload finishes, if the file's confidence score is high enough; otherwise when you approve it on the Approvals page. Until approved they are not in the totals.",
      "waitingNote": "These rows are uploaded but enter no total until you decide. They appear on the Held records page.",
      "linesSuffix": " (row {lines})",
      "unknownIssue": "{count} rows could not be read ({code})",
      "issues": {
        "amount_unreadable": "Amount could not be read in {count} rows{lines}",
        "amount_uncertain": "Amount is uncertain in {count} rows{lines}",
        "amount_zero": "Amount is zero in {count} rows{lines}",
        "date_unreadable": "Date could not be read in {count} rows{lines}",
        "date_ambiguous": "Date is ambiguous (day/month order) in {count} rows{lines}",
        "currency_unknown": "Currency is not stated in {count} rows{lines}",
        "currency_unreadable": "Currency could not be read in {count} rows{lines}",
        "direction_unknown": "It is unclear whether {count} rows are money in or out{lines}",
        "direction_file_unknown": "It is unclear whether {count} rows are money in or out{lines}",
        "balance_mismatch": "Amount and balance disagree in {count} rows{lines}",
        "balance_outside_chain": "{count} rows fall outside the balance chain{lines}",
        "balance_chain_start": "It could not be confirmed whether {count} rows are money in or out: the first row of the statement, with no earlier balance to compare it with{lines}",
        "summary_suspect": "{count} rows may be total rows{lines}",
        "opening_or_deposit": "{count} rows: is it the opening balance carried over, or a real deposit?{lines}",
        "opening_or_withdrawal": "{count} rows: is it the opening balance carried over, or a real payment?{lines}",
        "opening_or_movement": "{count} rows: is it the opening balance carried over, or a real movement?{lines}",
        "line_unreadable": "{count} rows could not be read{lines}",
        "malformed_row": "Columns may have shifted in {count} rows{lines}",
        "sheet_conflict": "{count} rows mix several accounts or overlapping sheets{lines}",
        "confidence_unknown": "Confidence is unknown for {count} rows{lines}",
        "confidence_low": "Confidence is low for {count} rows{lines}",
        "due_date_unreadable": "Due date could not be read in {count} rows{lines}",
        "document_held_together": "{count} rows wait because another row of the same document is held{lines}",
      },
      "currencyTitle": "Currency",
      "currencyCodes": "{code}: {count} rows",
      "currencyMixed": "There are several currencies; they are never added together and are shown separately.",
      "currencyNone": "The file does not state a currency and we do not guess. {count} rows will wait. After the upload the Held records page asks one question: \"What is the currency of these {count} rows?\" The currency you enter is applied to them together and your decision is recorded.",
      "currencyNoneConfirmed": "The file does not state a currency. {count} rows will wait. After the upload the Held records page asks one question: \"Are these {count} rows {code}?\" If you say yes they are accepted together and your decision is recorded.",
      "currencyAssumed": "In {count} rows the file did not state the currency; the company currency you confirmed ({code}) was used and the rows are marked \"assumed\".",
      "dateRange": "Date range: {first} – {last}",
      "totalsTitle": "Totals of the rows in the file",
      "totalsNote": "Only the sum of the accepted rows in this file; it is not a balance, and currencies are never added together. You can set it beside the totals on your bank's own screen.",
      "totalsIncome": "Total in",
      "totalsExpense": "Total out",
      "totalsCount": "Number of movements",
      "totalsUnknownCurrency": "Currency not stated",
      "totalsUnsummed": "{count} rows are not in these totals because their amount or direction is not known.",
      "totalsWaiting": "Waiting for your decision: {count} rows{amounts}; not in the totals.",
      "totalsWaitingIn": "in {amount}",
      "totalsWaitingOut": "out {amount}",
      "totalsWaitingUnknown": "{count} rows with an unclear amount or direction",
      "columnRecon": {
        "ok": "{currency}: opening {opening} + movements {movements} = {expected}; closing on the statement {closing}. It matches.",
        "off": "{currency}: opening {opening} + movements {movements} = {expected}; closing on the statement {closing}. It does not match (difference {difference}).",
        "between": "{currency}: opening {opening} + movements {movements} = {expected}; closing on the statement {closing}. The balances in between do not match.",
        "openingWaits": "{currency}: closing on the statement {closing}; the row balances match each other. The opening and the movements depend on your answer about the first row.",
        "openingWaitsOff": "{currency}: closing on the statement {closing}. It does not match (difference {difference}). The opening and the movements depend on your answer about the first row.",
        "openingWaitsBetween": "{currency}: closing on the statement {closing}; the balances in between do not match. The opening and the movements depend on your answer about the first row.",
        "partial": "{currency}: closing on the statement {closing}; the balance steps that could be checked ({counted}) match.",
        "partialOff": "{currency}: closing on the statement {closing}; of the balance steps that could be checked ({counted}), some do not match (difference {difference}).",
        "partialBetween": "{currency}: closing on the statement {closing}; of the balance steps that could be checked ({counted}), some do not match.",
        "skippedSteps": "Steps not counted: {count}. Their direction was read off the balance itself.",
        "firstLine": "First row that does not match: {line}.",
        "cannot": "The balance could not be checked: {reason}.",
        "reasons": {
          "bakiye_sutunu_yok": "there is no balance column",
          "bakiye_her_satirda_yok": "the first or last rows have no balance, or some rows fall outside the balances",
          "yon_ya_da_tutar_belirsiz": "some rows have an unclear direction or amount",
          "yon_bakiyeden": "the direction was read off the balance itself",
          "sira_belirsiz": "the order of the rows is unclear",
          "birden_cok_para_birimi": "the rows do not all appear to be in one currency",
          "para_birimi_okunamadi": "the currency of some rows could not be read",
          "birden_cok_sayfa": "the file has several sheets",
          "yanit_bekleyen_satir_var": "rows that may be totals are waiting for an answer",
        },
      },
      "reconTitle": "Balance check (opening + movements = closing)",
      "recon": {
        "tutuyor": "{currency}: opening {opening} + movements {movements} = closing {closing}. It matches.",
        "tutmuyor": "{currency}: opening {opening} + movements {movements} = {expected}, the file states closing {closing}. Difference: {difference}. Rows were not changed; check the file or the bank for the cause.",
        "hesaplanamadi": "The balance check could not be done: {reason}",
        "hesaplanamadiSatir": "The balance check could not be done: {count} row(s) could not be read{lines}. A row whose amount or direction is unknown can shift the difference by any amount, so we show no partial difference.",
        "hesaplanamadiHareket": "The balance check could not be done: {count} movement(s) could not be read{lines}. An unreadable movement can shift the difference by any amount, so we show no partial difference.",
        "unknownLines": "The position in the file of {count} row(s) is not known.",
        "yanitBekliyor": "Could not be checked: {count} row(s) are waiting for an answer{lines}. We can say whether it matches once they are answered.",
        "heldIncluded": "{count} held row(s) were added up too{lines}: this check compares the file's own figures with each other, and whether a row is accepted does not change it.",
        "linesMore": " (row {lines} and others)",
      },
      "reconReasons": {
        "acilis_ya_da_kapanis_bakiyesi_eksik_ya_da_birden_fazla": "the file has no opening or closing balance, or more than one",
        "acilis_veya_kapanis_bakiyesi_yok": "the file has no opening or closing balance",
        "bakiye_tutari_okunamadi": "a balance amount could not be read",
        "acilis_ve_kapanis_para_birimi_farkli": "opening and closing balance are in different currencies",
        "birden_cok_para_birimi_bakiye_hangisinde_belli_degil": "the file has several currencies and it is unclear which one the balance belongs to",
        "yonu_ya_da_tutari_belirsiz_satir_var": "some rows have an unclear direction or amount",
        "okunamayan_hareket": "some movements could not be read",
        "yanit_bekleyen_satir_var": "some rows are waiting for an answer",
      },
      "possibleDup": {
        "title": "May be the same transaction — you decide",
        "note": "These rows have the same day, amount and direction but a different description. They can be two separate transactions or two records of one; you are the one who knows. No row was skipped and you can still confirm.",
        "summary": "Show {count} rows",
        "shown": "Showing the first {shown} rows of {count}.",
        "line": "Row {line}",
        "noLine": "No row number",
        "twinFile": "its match is in this file",
        "twinRecords": "its match is already in your records",
        "badge": "May be the same transaction",
      },
      "columnDecisions": {
        "title": "How the columns were read",
        "heldOne": "that row",
        "heldMany": "those rows",
        "order": {
          "gun_once": "day-first",
          "ay_once": "month-first",
        },
        "sign": {
          ",": "a comma",
          ".": "a dot",
        },
        "dateMajority": "In the “{column}” column, {won} of the {total} cells that show the order are {order}; {minority} cell(s) disagree, so {held} were held{lines}.",
        "decimalMajority": "In the “{column}” columns, {won} of the {total} cells that show the decimal sign use {sign}; {minority} cell(s) disagree, so {held} were held{lines}.",
        "dateConflict": "The day/month or month/day order of the “{column}” column could not be decided: {day} cells say day/month, {month} say month/day, and neither reached the threshold of at least {percent}% and at least {min} cells. {held}",
        "dateHeld": "Rows with an unclear date are held. You can write the dates in one order and upload again, or decide those rows yourself on the Held records page.",
        "dateNoneHeld": "No row is held because of this.",
        "decimalConflict": "The decimal sign of the “{column}” columns could not be decided: {comma} cells show a comma, {dot} show a dot, and neither reached the threshold of at least {percent}% and at least {min} cells. {held}",
        "decimalHeld": "Rows with an unclear amount are held. You can write the amounts in one format and upload again, or decide those rows yourself on the Held records page.",
        "decimalNoneHeld": "No row is held because of this.",
        "unknown": "A reading decision was recorded for the “{column}” column but we do not know its kind ({code}); its detail cannot be shown.",
      },
      "sampleTitle": "Sample of the rows read",
      "sampleCols": {
        "date": "Date",
        "description": "Description",
        "amount": "Amount",
        "direction": "Direction",
      },
      "direction": {
        "income": "in",
        "expense": "out",
      },
      "noValue": "none",
      "warningsTitle": "Things to note",
      "warnings": {
        "para_birimi_belirtilmemis": "{adet} rows do not state a currency in the file.",
        "mutabakat_tutmuyor": "Opening and closing balance do not match the movements; the difference is shown above.",
        "tarih_sirasi_belirsiz": "The day/month order of the dates could not be told from the file; those rows wait.",
        "birden_cok_sayfa": "The file has {adet} sheets; all were read.",
        "okuyucu_degisti": "The file could not be read by the first reader and another one was used; review the rows.",
        "satir_hesaba_katilamadi": "{adet} rows could not be accounted for.",
        "hesap_bilinmiyor_tekrar": "The file states no account number (IBAN); {adet} rows count as already uploaded because their date, description and amount are the same. They count the same even if they belong to another account.",
        "daha_once_yuklenmis_olabilir": "May have been uploaded before: {adet} rows. The same rows are in another upload and only one of the two files states an account number (IBAN); whether it is the same account or another is unknown. These rows enter no total; you decide with one question on the Approvals page.",
        "ileri_tarihli": "This file has {adet} rows dated after today; the latest date is {son}. Nothing is blocked: the rows are added with the dates in the file.",
        "hepsi_zaten_kayitli": "Every movement in this file is already recorded; confirming adds no new records.",
        "okuma_notu": "{metin}",
        "iki_haneli_yil": "MT940 dates carry a two-digit year; years were read as 20YY.",
        "giris_tarihi_yok": "{adet} movements have no entry date; the value date was used.",
        "iptal_hareketi": "{adet} reversal movements (RC/RD); direction read per the SWIFT definition: RC is money out, RD is money in.",
        "bakiye_okunamadi": "A balance field could not be read (file line {satir}).",
        "satir_okunamadi": "A movement line could not be read (file line {satir}); it was set aside as held.",
        "tarih_okunamadi": "A movement date is not valid (file line {satir}).",
        "tutar_okunamadi": "A movement amount could not be read (file line {satir}).",
        "bilinmeyen_alan": "An unrecognised MT940 field was kept as it is (file line {satir}).",
        "cok_ekstre": "There are many statements; the rest were not read.",
        "baslangic_yok": "A section starts without a statement header (:20:).",
        "para_birimi_yok": "A statement's currency could not be read from its balance fields.",
        "olasi_mukerrer": "{adet} rows may be the same transaction; you decide. None was skipped.",
        "sutun_karari_cogunlukla": "In the “{sutun}” column {azinlik} cell(s) disagreed with the majority reading; those rows are held.",
        "sutun_karari_celiskili": "The reading of the “{sutun}” column could not be decided; rows with an unclear cell are held.",
      },
      "unknownWarning": "There is a note about the file ({code}) but this version cannot show what it says. Please review the file.",
      "direct": "There is no preview for this file type; if you confirm it is added directly.",
      "previewFailed": "The preview could not be prepared.",
    },
    recent: {
      "title": "Recent uploads",
      "empty": "No documents yet. Drop your first file above.",
      "failed": "Recent uploads could not be read.",
      "colFile": "Document",
      "colStatus": "Status",
      "colArrived": "Arrived",
      "statuses": {
        "pending": "Queued",
        "ingesting": "Being read",
        "analyzing": "Being calculated",
        "awaiting_review": "Awaiting approval",
        "completed": "In the route",
        "failed": "Could not be read"
      }
    },
  },
  chat: {
    title: "CFO Assistant",
    welcomeBody: "Ask anything about your financial data — reports, risks, forecasts.",
    suggestions: {
      financial: "Financial position",
      cash: "Cash & forecast",
      risk: "Risk & alerts",
      q: {
        topExpenses: "What were the biggest expenses this month?",
        margins: "How are margins trending?",
        ebitda: "Show EBITDA and drivers",
        cashOutlook: "What does cash look like next month?",
        runway: "What is our runway at this burn?",
        baseNetCash: "What is net cash in the base scenario?",
        anomalies: "Are there any anomalies this month?",
        budgetBreaches: "Where did we breach budget?",
        taxObligations: "What are our upcoming tax obligations?",
      },
    },
    followups: {
      detail: "Detail",
      improve: "How to improve",
      benchmark: "Compare to sector",
      actions: "Recommended actions",
    },
    noJob: {
      heading: "Start an analysis first",
      body: "Upload a financial document — the assistant becomes available once the analysis finishes.",
      cta: "Upload document",
    },
    copyAria: "Copy message",
    thinkingAria: "Assistant is typing",
    clearAria: "Clear conversation",
    clear: "Clear",
    sendAria: "Send",
    inputAria: "Chat message",
    placeholder: "Ask a financial question or “what if X”…",
    typing: "Generating answer…",
    mode: {
      toStream: "Switch to stream",
      toGrounded: "Switch to grounded",
      grounded: "Grounded (RAG + KPI)",
      stream: "Stream",
      ws: "WS Streaming",
      sse: "SSE Streaming",
    },
    simulation: {
      detected: "Simulation question detected — the NL Simulation Engine will be used",
      done: "Simulation complete.",
      failed: "Simulation could not be run.",
      headcount: "Headcount simulation",
      cascade: "Cascade risk",
      scenario: "Scenario analysis",
    },
    errorPrefix: "Something went wrong: ",
    unknownError: "Unknown error",
    disclaimer: "AI answers should be verified with your accountant.",
    footer: "Enter to send · Shift+Enter for a new line · AI answers should be verified with your accountant.",
  },
  budget: {
    title: "Budget comparison",
    subtitle: "Planned vs. actual spend · {period}",
    thisPeriod: "This period",
    summary: {
      budgeted: "Budget",
      actual: "Actual",
      variance: "Variance",
      variancePct: "Variance (%)",
      categoriesOver: "{count} categories over",
    },
    chart: {
      heading: "Variance by category (%)",
      hint: "Positive = over budget · Negative = saving",
      tooltip: "Variance",
    },
    table: {
      heading: "Budget comparison table",
      colCategory: "Category",
      colBudget: "Budget",
      colActual: "Actual",
      colVariance: "Variance",
      colStatus: "Status",
    },
    empty: {
      heading: "No budget data",
      body: "Add budget data when starting the analysis — send budget_input with the analysis request to get a comparison.",
      cta: "Upload document",
    },
    noBudget: {
      heading: "No budget comparison",
      body: "No budget data was provided for this analysis. Add the budget_input parameter when starting it.",
    },
    cfoCommentary: "CFO commentary",
  },
  tax: {
    title: "Tax analysis",
    subtitle: "{month} · VAT, withholding and corporate tax estimate",
    subtitleCalendar: "{month} period · tax deadlines and what the books show as paid",
    notComputed: {
      heading: "Tax amount not computed",
      body: "Applying a fixed rate to transaction totals cannot know deductions, carried-forward VAT, loss offsets or exemptions, and the rates have no recorded official source. Take the amount from your return or your accountant. Below are only the deadlines and the tax payments recorded in the books.",
    },
    legacy: {
      banner: "This is an older stored analysis: the amounts were estimated at fixed rates (VAT 20%, withholding 15%, social security 22.5%, corporate tax 25%). Those rates have no recorded official source, and the estimate ignores deductions, carried-forward VAT, loss offsets and exemptions. The record was not changed. A new analysis shows \"not computed\" instead of an amount.",
      dateNote: "due day not verified (older record): confirm with your accountant",
    },
    kpi: {
      vatNet: "VAT (net)",
      vatSub: "Output: {output} / Input: {input}",
      withholding: "Withholding",
      salaryBase: "Salary base: {amount}",
      ssi: "SSI employer",
      ssiSub: "Including total payroll load",
      corporate: "Corporate tax",
      effectiveRate: "Effective rate: {rate}",
      total: "Total tax burden",
      paid: "Paid per the books",
      paidSub: "{n} payments · from the ledger, not an estimate",
    },
    calendar: {
      heading: "Payment calendar",
      subtitle: "Estimated obligations for {month} and their due dates",
      empty: "No upcoming tax payments.",
      daysLeft: "{count} days left",
      today: "Today!",
      overdue: "Overdue",
      subtitleCalendar: "Tax deadlines for the {month} period; no amount is computed",
      amountNotComputed: "amount not computed",
      verified: "verified",
      unverified: "not verified — confirm with your accountant",
      source: "Source: {source}, checked {date}",
      applicability: "Whether it applies to your company is not known.",
    },
    breakdown: {
      heading: "Tax breakdown",
      subtitle: "Estimated tax obligations for {month}",
      colLine: "Line item",
      colAmount: "Amount",
      rows: {
        outputVat: "Output VAT (from sales)",
        inputVat: "Input VAT (from purchases, deductible)",
        netVat: "Net VAT payable",
        grossSalary: "Gross salary payments",
        incomeTax: "Income tax withholding (%15)",
        ssiEmployer: "SSI employer share (%22.5)",
        payrollTax: "Total payroll tax",
        taxableIncome: "Taxable income",
        corporateEst: "Corporate tax estimate (%25)",
      },
    },
    empty: {
      heading: "No tax data",
      body: "Upload a financial document and run an analysis — tax calculations are made automatically.",
      cta: "Upload document",
    },
    noTax: {
      heading: "No tax calculation found",
      body: "No tax data is available for this analysis. Re-run the analysis.",
    },
    advisorCommentary: "Tax advisor commentary",
  },
  trends: {
    title: "Period analysis & trends",
    subtitle: "{range} · {months} months of data",
    badges: {
      improving: "Improving",
      declining: "Declining",
      stable: "Stable",
      insufficient: "Insufficient data",
    },
    kpi: {
      overall: "Overall direction",
      monthsData: "{count} months of data",
      revenue: "Revenue trend",
      expenses: "Expense trend",
      expenseUp: "↑ increase = bad",
      net: "Net trend",
    },
    mom: {
      heading: "Month over month (MoM)",
      revenue: "Revenue",
      expenses: "Expenses",
      net: "Net cash flow",
      empty: "At least 2 months of data are needed to compare.",
    },
    yoy: {
      heading: "Year over year (YoY)",
      empty: "12+ months of data are needed for a YoY comparison.",
    },
    chart: {
      heading: "Monthly trend chart",
      subtitle: "Revenue, expense and net cash flow trend",
      empty: "The trend chart needs at least 2 months of data.",
      revenue: "Revenue",
      expense: "Expense",
      net: "Net",
    },
    table: {
      heading: "Monthly summary table",
      colMonth: "Month",
      colRevenue: "Revenue",
      colExpense: "Expense",
      colNet: "Net",
    },
    empty: {
      heading: "No trend data",
      body: "Upload a document containing at least 2 months of data.",
      cta: "Upload document",
    },
    noTrend: {
      heading: "No period analysis found",
      body: "Not enough period data for this analysis. At least 2 months are needed.",
    },
    cfoAnalysis: "CFO analysis",
  },
  comparison: {
    title: "Period comparison",
    subtitle: "Q1 vs Q2, 2023 vs 2024 — compare financial metrics side by side",
    refresh: "Refresh",
    errors: {
      jobs: "Jobs could not be loaded",
      compare: "Comparison failed",
    },
    selector: {
      heading: "Period selection",
      empty: "No analyses to compare. Upload at least 2 periods.",
      hint: "You can select 2–3 periods. {selected}/{total} selected.",
      comparing: "Comparing…",
      compare: "Compare",
    },
    metrics: {
      colMetric: "Metric",
      labels: {
        revenue: "Revenue",
        gross_profit: "Gross profit",
        gross_margin: "Gross margin",
        ebitda: "EBITDA",
        ebitda_margin: "EBITDA margin",
        net_income: "Net income",
        net_margin: "Net margin",
        opex: "OpEx",
        cash_flow: "Cash flow",
      },
    },
    emptyResult: {
      heading: "Ready to compare",
      body: "Pick 2–3 periods from the left panel to compare.",
    },
    summary: "Summary",
    changesHeading: "Changes between periods",
    chart: {
      heading: "Revenue vs margin trend",
      revenue: "Revenue (million {currency})",
      margin: "Net margin (%)",
    },
    info: "You can select up to 3 periods. The comparison shows the differences, percentage changes and trends between each period's financial indicators.",
  },
  sensitivity: {
    title: "What-if analysis",
    subtitle: "What would your net income be if the variables sat at different levels?",
    noJob: {
      heading: "Analysis required",
      body: "Run a CFO analysis first to use sensitivity analysis.",
      cta: "Upload data",
    },
    tabs: {
      matrix: "2D matrix",
      single: "Single variable",
    },
    varsLoading: "Loading variables…",
    labels: {
      rowVar: "Row variable (Y axis)",
      colVar: "Column variable (X axis)",
      singleVar: "Variable to analyse",
    },
    run: "Run analysis",
    calculating: "Calculating…",
    error: "Error: a CFO analysis must be run first.",
    needAnalysis: "Run a CFO analysis before using sensitivity analysis.",
    info: {
      body: "Pick your variables above and click {run}.",
      ex1: "What if headcount drops 20%?",
      ex2: "What if prices rise 10%?",
      ex3: "What if operating expenses change?",
    },
    heatmap: {
      heading: "Sensitivity matrix",
      subtitle: "{row} (rows) × {col} (columns)",
      showMargin: "Show margin %",
      showNet: "Show net income",
      legendHigh: "Highest",
      legendBase: "Base",
      legendLow: "Lowest",
      baseNet: "Base net income:",
      bestCase: "Best case",
      worstCase: "Worst case",
      marginTooltip: "Margin: {val}%",
      netTooltip: "Net income: {val}",
    },
    single: {
      heading: "{label} analysis",
      subtitle: "How net income is affected as this variable changes",
      breakeven: "Break-even: net income hits zero at a {threshold}% change",
      tooltip: "Net income",
    },
  },
  forecast: {
    title: "12-month forecast",
    fan: {
      heading: "Monte Carlo projection fan",
      tip: "The shaded band represents the full range between optimistic and pessimistic scenarios",
      hint: "Shaded band = scenario spread · solid line = base case",
      empty: "No projection data available",
      band: "Confidence band",
      pessimistic: "Pessimistic",
      optimistic: "Optimistic",
      base: "Base",
    },
    kpi: {
      baseNet: "Base case 12-month net",
      optimisticUpside: "Optimistic upside",
      pessimisticDownside: "Pessimistic downside",
      vsBase: "vs base case",
    },
    table: {
      heading: "Scenario comparison",
      hint: "Click a row to view its monthly breakdown below",
      colScenario: "Scenario",
      colNet: "12-month net",
      colAssumption: "Assumption",
      ariaLabel: "Forecast scenarios",
    },
    breakdown: {
      heading: "{label} — monthly breakdown",
      subtitle: "Revenue, expenses and net cash flow per month",
      revenue: "Revenue",
      expenses: "Expenses",
      net: "Net",
    },
    empty: {
      heading: "No forecast data",
      body: "Upload a financial document and run an analysis to generate 12-month forecasts.",
      cta: "Upload document",
    },
  },
  integrations: {
    title: "Integrations",
    subtitle: "Connect your accounting software, bank and e-Invoice",
    loading: "Loading…",
    neverSynced: "Never synced",
    ago: {
      justNow: "Just now",
      mins: "{count} min ago",
      hours: "{count} h ago",
      days: "{count} d ago",
    },
    card: {
      lastSync: "Last sync",
      lastCount: "Last transactions",
      itemsCount: "{count} items",
      transactions: "{count} transactions",
      tokenExpired: "OAuth token expired — reconnect",
      confirmRemove: "Delete?",
      syncError: "Sync error",
      syncWarning: "Sync warning",
      remove: "Remove",
      removeConfirm: "Remove this integration?",
    },
    connect: {
      heading: "Connect with a file",
      subtitle: "Drop the Excel, CSV or PDF files from your software — the system figures out what they are.",
      cta: "Connect my data",
    },
    file: {
      heading: "CSV sync",
      loading: "Loading…",
      empty: "No sync performed yet.",
      dropHint: "Drag a CSV file or select",
      logoHint: "Logo Tiger: voucher list, account movements",
      processing: "Processing…",
      submit: "Upload and start CFO analysis",
      success: "{count} transactions synced",
      successStarted: "{count} transactions synced — CFO analysis started",
    },
    connected: "Connected integrations",
    addHeading: "Add integration",
    allConnected: "All supported integrations are connected.",
    logs: {
      heading: "Sync log",
      historyHeading: "Sync history",
      toCfo: "→ CFO",
    },
    erp: {
      heading: "ERP integrations",
      logoTiger: "Logo Tiger CSV Sync",
      mikro: "Mikro ERP CSV Sync",
    },
    csv: {
      heading: "CSV file sync",
      bothConnected: "You have connected both file-based integrations.",
    },
    providers: {
      parasut: { label: "Paraşüt", description: "Cloud accounting — invoices and expenses" },
      logo_tiger: { label: "Logo Tiger", description: "ERP — vouchers and account movements via CSV" },
      mikro: { label: "Mikro ERP", description: "ERP — vouchers and account movements via CSV" },
      netsis: { label: "Netsis", description: "ERP — inventory and finance modules" },
    },
  },
  intelligence: {
    title: "Company indicators",
    subtitle: "Indicators read from the uploaded data; they rest on assumptions",
    refresh: "Refresh",
    goldenPath: "Live data and decision brief ready",
    empty: {
      heading: "No indicators yet",
      bodyLong: "Indicators appear once a bank statement or an open-invoice list has been uploaded.",
      ctaCommand: "Command Center →",
    },
  },
  anomalies: {
    title: "Anomaly Detection",
    subtitle: "AI-powered financial anomaly scanner",
    issuesFound: "{count} issues found",
    dismissedCount: "({count} dismissed)",
    filters: {
      all: "Total",
      critical: "Critical",
      high: "High",
      medium: "Medium",
      low: "Low",
      ariaBy: "Filter by {label}",
      allTypes: "All types",
      ariaType: "Filter by anomaly type",
      clear: "Clear filters",
      shown: "{count} shown",
      noMatch: "No anomalies match the current filters.",
    },
    types: {
      duplicate_payment: "Duplicate Payment",
      unusual_amount: "Unusual Amount",
      unusual_vendor: "Unusual Vendor",
      vendor_concentration: "Vendor Concentration",
      negative_cashflow_streak: "Negative Cash Flow Streak",
      expense_spike: "Expense Spike",
      missing_revenue: "Missing Revenue",
      round_number: "Round Number Pattern",
      late_payment: "Late Payment",
      fx_concentration: "FX Concentration",
    },
    acknowledged: "Acknowledged",
    showAck: "Show acknowledged",
    hideAck: "Hide acknowledged",
    dismissed: "Dismissed",
    rescan: "Re-scan",
    scanning: "Scanning…",
    ariaRescan: "Re-scan for anomalies",
    restore: "Restore",
    dismiss: "Dismiss",
    ariaRestore: "Restore anomaly",
    ariaDismiss: "Acknowledge anomaly",
    confidence: "Confidence: {pct}%",
    rca: {
      open: "Explain with AI",
      close: "Close",
      heading: "🔍 Root Cause Analysis",
      analyzing: "Analyzing…",
      error: "Analysis could not be started.",
    },
    empty: {
      heading: "No anomaly data",
      body: "Complete an analysis first, then scan for anomalies.",
      cta: "Upload document",
    },
    clean: {
      heading: "All clear",
      body: "No anomalies detected in your financial data.",
    },
  },
  reports: {
    title: "Reports",
    subtitle: "Download or preview generated financial reports",
    close: "Close",
    closePreview: "Close preview",
    download: "Download",
    downloadJson: "Download JSON",
    downloaded: "Downloaded",
    preparing: "Preparing…",
    preview: "Preview",
    previewLabel: "Preview {type}",
    jsonPreview: "JSON preview · {date}",
    loading: "Loading…",
    error: "Failed to load",
    loadError: "Failed to load reports. The analysis may still be running.",
    pickAnalysis: "Reports of which upload",
    optionLabel: "{file} · {date}",
    scorecard: {
      title: "Forecast scorecard",
      intro: "The radar's earlier saved forecast is compared with the balance the ledger actually shows. If the gap grows, you see it here.",
      failed: "The forecast scorecard could not be read.",
    },
    jsonOnly: "JSON only",
    pilotSubtitle: "Files that leave the product in the pilot",
    pilotExports: {
      intro: "Two files leave the product in the pilot: the weekly summary and the decision history.",
      weekLabel: "Weekly summary (printable page, can be saved as PDF)",
      weekNote: "The same page as the week, laid out as an A4 sheet.",
      decisionsLabel: "Decision history (CSV and Excel)",
      decisionsNote: "Who decided what and when, with the figures shown at that moment.",
    },
    generated: "{count} report generated",
    generatedPlural: "{count} reports generated",
    empty: {
      heading: "No reports yet",
      body: "Run an analysis from the Upload page to generate P&L, cash flow, and forecast reports.",
      cta: "Upload document",
    },
    types: {
      full: { label: "Full Financial Report", description: "Complete P&L, cash flow, forecast, and KPIs" },
      pnl: { label: "P&L Statement", description: "Profit & loss with OPEX breakdown" },
      cashflow: { label: "Cash Flow Statement", description: "Operating, investing, and financing activities" },
      forecast: { label: "12-Month Forecast", description: "Scenario analysis with Monte Carlo simulation" },
    },
  },
  templates: {
    title: "CSV templates",
    subtitle: "Download sample CSV files for each agent and adapt them to your own data",
    upload: "Upload data",
    downloadAll: "Download all ({count} files)",
    templatesCount: "{count} templates",
    columns: "Columns",
    downloadFile: "Download {file}",
    howto: {
      heading: "How to use?",
      step1: "Download the domain template you need (e.g. CHRO → Employee list)",
      step2: "Fill the template with your own data — do not change the column names",
      step3: "Upload the bank statement and domain files on the Data upload page",
      step4: "AI agents will combine all data to produce a comprehensive analysis",
    },
  },
  notifications: {
    title: "Notifications",
    subtitle: "System and analysis alerts",
    levels: {
      critical: "Critical",
      error: "Error",
      warning: "Warning",
      info: "Info",
    },
    ago: {
      justNow: "just now",
      mins: "{count} minutes ago",
      hours: "{count} hours ago",
      days: "{count} days ago",
    },
    priority: "Priority: {score}",
    markRead: "Mark as read",
    markAllRead: "Mark all as read",
    delete: "Delete",
    prefs: {
      heading: "Notification preferences",
      channels: "Channels",
      channelDashboard: "Dashboard",
      channelEmail: "Email",
      channelSlack: "Slack",
      minSeverity: "Minimum severity",
      sevInfo: "Info (all)",
      sevWarning: "Warning and above",
      sevCritical: "Critical only",
      slackUrl: "Slack Webhook URL",
      slackTest: "Test",
      slackSending: "Sending…",
      slackSuccess: "✓ Test message sent",
      slackError: "Slack test failed",
      emailRecipients: "Email recipients (comma-separated)",
      save: "Save",
      saving: "Saving…",
      saved: "✓ Saved",
    },
    tabs: {
      all: "All",
      unread: "Unread",
      settings: "Settings",
    },
    filters: {
      all: "All",
    },
    empty: "No notifications found",
    emptyUnread: "No unread notifications",
  },
  smmm: {
    title: "SMMM Portal",
    subtitle: "{name} — multi-client management",
    panelFallback: "Accountant panel",
    refresh: "Refresh",
    close: "Close",
    cancel: "Cancel",
    loadError: "Could not load data. Please try again.",
    deleteConfirm: "Remove this client from the list? Past records are kept.",
    deleteError: "Could not remove the client",
    addClientButton: "Add client",
    odaNo: "Chamber reg. no: {no}",
    notRegistered: {
      body: "There is no accountant profile yet. This module is for accountants: register as SMMM to manage all your client companies from a single panel.",
      cta: "Register as SMMM",
    },
    register: {
      title: "SMMM registration",
      save: "Save",
      saving: "Saving…",
      saveError: "Registration failed",
      fields: {
        unvan: "Title (SMMM / YMM)",
        firmaAdi: "Company name",
        vergiNo: "Tax no.",
        odaNo: "Chamber registration no.",
        il: "Province",
        telefon: "Phone",
      },
    },
    addClient: {
      title: "Add new client",
      submit: "Add client",
      adding: "Adding…",
      firmaAdiRequired: "Company name is required",
      addError: "Could not add the client",
      fields: {
        firmaAdi: "Company name *",
        firmaAdiPlaceholder: "e.g. ABC Yazılım A.Ş.",
        vergiNo: "Tax no.",
        il: "Province",
        ilPlaceholder: "Istanbul",
        sektor: "Sector",
        buyukluk: "Size",
        notlar: "Notes",
      },
    },
    stage: {
      veri_yok: "No data",
      basarisiz: "Failed",
      onay_bekliyor: "Awaiting approval",
      analiz_edildi: "Analyzed",
      muhurlendi: "Sealed",
    },
    attention: {
      pendingEntries: "{count} entries awaiting your approval",
      reviewNeeded: "Needs review",
      noFiles: "No files uploaded yet",
      nothingPending: "Nothing pending",
    },
    actions: {
      analyze: "Start analysis",
      analyzeAria: "Start analysis for {name}",
      delete: "Delete client",
      deleteAria: "Delete client {name}",
    },
    summary: {
      total: "Total clients",
      analyzed: "Analyzed",
      awaitingYou: "Waiting on you",
      sealed: "Sealed",
      pendingEntries: "{count} entries",
    },
    table: {
      title: "Client list",
      count: "{count} clients",
      cols: {
        firma: "Company",
        sektor: "Sector",
        il: "Province",
        saglik: "Health",
        durum: "Status",
        sonAnaliz: "Last analysis",
        islem: "Actions",
      },
    },
    empty: {
      heading: "No clients yet",
      body: "Add a client to start an analysis.",
      cta: "Add your first client",
    },
  },
  smmmOnay: {
    title: "SMMM Approval Queue",
    subtitle: "The agent prepares, the accountant approves in one click",
    refresh: "Refresh",
    cancel: "Cancel",
    processing: "Processing…",
    loadError: "Could not load the data",
    pendingBadge: "{count} pending",
    status: {
      bekliyor: "Pending",
      onaylandi: "Approved",
      duzeltildi: "Corrected",
      reddedildi: "Rejected",
    },
    filters: {
      all: "All",
      bekliyor: "Pending",
      onaylandi: "Approved",
      duzeltildi: "Corrected",
      reddedildi: "Rejected",
    },
    bulk: {
      selectAll: "Select all ({count})",
      confirm: "Approve all {count} entries?",
      approve: "Bulk approve {count} entries",
      error: "Bulk approval failed",
    },
    duzelt: {
      title: "Account code correction",
      codeLabel: "Account code *",
      codePlaceholder: "e.g. 320",
      nameLabel: "Account name *",
      namePlaceholder: "e.g. Vendors",
      reasonLabel: "Reason (optional)",
      save: "Save correction",
      saving: "Saving…",
      codeRequired: "Account code is required",
      nameRequired: "Account name is required",
      saveError: "Could not save the correction",
    },
    red: {
      title: "Reject entry",
      reasonLabel: "Rejection reason *",
      reasonPlaceholder: "Why was it rejected?",
      submit: "Reject",
      reasonRequired: "A rejection reason is required",
      rejectError: "Could not reject the entry",
    },
    card: {
      noDescription: "No transaction description",
      selectAria: "Select {name}",
      showOriginal: "View original entry",
      hideDetails: "Hide details",
    },
    actions: {
      approve: "Approve",
      correct: "Correct and approve",
      reject: "Reject",
      approveError: "Could not approve.",
    },
    empty: {
      allApproved: "All entries approved — the queue is empty!",
      allApprovedBody: "Low-confidence transactions land here when a new analysis runs.",
      noRecords: "No entries with this filter",
      noRecordsBody: "Choose a different filter or start an analysis.",
    },
  },
  audit: {
    title: "Internal Audit Dashboard",
    subtitle: "Findings tracking, control effectiveness, and audit coverage analysis",
    loadSample: "Load sample data",
    run: "Run audit",
    analyzing: "Analyzing…",
    unknownError: "Unknown error",
    validationError: "At least one data source (findings, controls or coverage CSV) is required.",
    pipelineError: "Pipeline error:",
    form: {
      company: "Company name",
      period: "Audit period",
      findingsCsv: "Findings CSV",
      controlsCsv: "Controls CSV",
      coverageCsv: "Coverage CSV",
      csvPlaceholder: "Paste CSV data...",
    },
    heatmap: {
      title: "Control Effectiveness Heatmap (IIA Maturity)",
      cellTooltip: "{category} - {type}: {pct}%",
      cellValue: "{pct}%",
      types: { design: "Design", operating: "Operating" },
    },
    trend: {
      title: "Repeat Findings Trend",
      repeat: "Repeat",
      newFindings: "New",
    },
    gantt: {
      title: "90-Day Audit Plan",
      footer: "Total: {days} days | Parallel: {count} audits | Coverage: {coverage}%",
      riskLevels: { high: "High", medium: "Medium", low: "Low" },
      tasks: {
        it: "IT Infrastructure",
        finance: "Financial Controls",
        hr: "HR Operations",
        vendor: "Vendor Management",
        security: "Information Security",
      },
    },
    modal: {
      severity: "Severity",
      status: "Status",
      category: "Category",
      owner: "Owner",
      dueDate: "Due date",
      daysLate: "{count} days overdue",
      remediationStatus: "Remediation status",
      close: "Close",
    },
    summary: {
      heading: "Audit Summary",
      overallScore: "Overall score",
      maturity: "Maturity",
    },
    topFindings: "Top Findings ({count})",
    sort: {
      severity: "Severity",
      dueDate: "Due date",
      overdue: "Days overdue",
    },
  },
  risk: {
    title: "Risk Dashboard",
    loading: "Loading...",
    run: "Run analysis",
    noDataBody:
      "No measured risk indicator. Cash runway or profit margin was not found in the financial report and no KRI file was uploaded. Estimated indicators are not produced.",
    tabs: {
      overview: "Overview",
      matrix: "Risk Matrix",
      cascade: "Cascades ({count})",
      categories: "Categories",
    },
    empty: {
      heading: "Risk analysis has not run yet",
      bodyWithData: "Company data is available. Click the button to start the analysis.",
      bodyNoData: "There is no company data yet. First upload a bank statement or an invoice list; the risk analysis runs on it.",
      uploadCta: "Upload documents",
      cta: "Start risk analysis",
    },
    kpi: {
      posture: "Risk posture",
      noMeasuredKri: "no measured KRI",
      red: "Red KRIs",
      totalCount: "{count} total",
      amber: "Amber KRIs",
      greenCount: "{count} green",
      cascade: "Cascade Risk",
      domainsAffected: "{count} domains affected",
      sources: "KRI sources: {sources}",
    },
    lists: {
      red: "🔴 Red KRIs",
      amber: "🟡 Amber KRIs",
      cascadeReady: "⚡ Can Trigger Cascade",
    },
    matrix: {
      legend: "Risk matrix: likelihood × impact. Each dot represents one KRI.",
      axis: "Likelihood ↑ / Impact →",
      likelihood: {
        rare: "Rare",
        unlikely: "Unlikely",
        possible: "Possible",
        likely: "Likely",
        almostCertain: "Almost Certain",
      },
      impact: {
        insignificant: "Insignificant",
        minor: "Minor",
        moderate: "Moderate",
        major: "Major",
        critical: "Critical",
      },
    },
    categories: {
      financial: "Financial",
      people: "Human Resources",
      technology: "Technology",
      market: "Market",
      operational: "Operational",
      compliance: "Compliance",
    },
    cascadeEmpty: "No KRI that could trigger a cascade risk was found.",
    cascade: {
      title: "Cascade Risk Simulator",
      subtitle:
        "\"What happens if…?\" — How does a single triggering event affect every department?",
      disclaimer:
        "This screen is a scenario tool: cascade effects are calculated with generally accepted industry rules. They are not ratios measured from your historical data; the results are not a forecast but a \"where should I look if such an event happens\" checklist.",
      assumptionNote:
        "This screen is a scenario tool. The scores, durations and percentages are general assumptions; they were not calculated from your company data. Use the result to see where to look if such an event happens.",
      assumed: "estimate — general assumption",
      triggers: {
        heading: "Trigger Scenario",
        cash_crisis: {
          label: "Cash Crisis",
          desc: "What happens if cash reserves drop to a critical level?",
        },
        revenue_drop: {
          label: "Revenue Drop",
          desc: "How is every department affected if revenue falls sharply?",
        },
        key_person_loss: {
          label: "Key Person Loss",
          desc: "If the CTO, CPO or a critical executive leaves?",
        },
        cyber_incident: {
          label: "Cyber Attack",
          desc: "If a data breach or ransomware attack happens?",
        },
        custom: {
          label: "Custom Scenario",
          desc: "Define your own scenario",
        },
      },
      severity: {
        heading: "Severity Level",
        low: "Low",
        medium: "Medium",
        high: "High",
        critical: "Critical",
      },
      context: {
        heading: "Financial Context (Optional)",
        hint: "Enter these values to make the simulation more realistic.",
        burnRate: "Monthly burn rate ({symbol})",
        revenue: "Monthly revenue ({symbol})",
        runway: "Cash runway (months)",
        headcount: "Headcount",
      },
      customDesc: {
        label: "Scenario description",
        placeholder: "e.g. Our main supplier went bankrupt and we have no stock for 3 months…",
      },
      run: "Run Simulation",
      running: "Simulating…",
      errorPrefix: "Error:",
      errorFallback: "Simulation failed",
      empty: {
        heading: "Simulation ready",
        body:
          "Pick a scenario and a severity level from the left panel, then press the \"Run Simulation\" button.",
      },
      loading: {
        heading: "Calculating impact…",
        body: "Analyzing cascade effects across all domains",
      },
      result: {
        idLabel: "Simulation #{id}",
        riskLevel: "{level} risk",
        recovery: "~{weeks} weeks to recovery",
        priorities: "Urgent Priorities",
        sequence: "Cascade Impact Flow",
        domainHeading: "Domain Impact Analysis",
        impactScoreAria: "Impact score: {score}/100",
        timeToImpact: "Impact within {weeks} weeks",
      },
      card: {
        show: "Details & Actions",
        hide: "Hide",
        secondary: "Secondary Effects",
        actions: "Recommended Actions",
      },
    },
  },
  simulation: {
    title: "Simulation Center",
    subtitle: "Simulate economic and management scenarios, analyze their C-Suite impact.",
    goldenPath: "Live sync + semantic brief ready — simulations use canonical baselines.",
    tip: {
      label: "Tip:",
      body:
        "When company data is loaded, simulations use your real financial metrics. For now you can work with sample values.",
    },
    tabs: {
      cascade: {
        label: "Cascade Risk",
        desc: "Simulate how a risk event spreads across all domains",
      },
      counterfactual: {
        label: "Action Analysis",
        desc: "See the CFO + CHRO + CTO + CMO impact of a decision",
      },
      nl: {
        label: "Natural Language",
        desc: "Ask a question like \"What happens if I hire 5 engineers?\"",
      },
    },
    actionResult: {
      noAssumption: "no assumption entered",
      noAssumptionHelp: "The optimistic and pessimistic results are calculated from your own assumption; none was entered, so only the base result exists.",
      inFinance: "in the finance line",
    },
  },
  iliskiliTaraf: {
    title: "Related Party Register",
    subtitle:
      "The persons and entities your company is connected to. An entry against a registered party goes to the owner's approval and to the declaration when it enters the journal — TMS 24 makes disclosure of these transactions mandatory.",
    loading: "Loading…",
    relationships: {
      ortak: "Partner",
      yonetici: "Executive",
      aile: "Family member",
      istirak: "Subsidiary stake",
      anaOrtaklik: "Parent undertaking",
      kilitPersonel: "Key personnel",
      diger: "Other",
    },
    matchedOn: {
      taxId: "tax ID number",
      exactName: "exact name",
      nameInText: "name appearing in the description",
    },
    errors: {
      load: "Could not load the register",
      add: "Could not be added",
      remove: "Could not be removed",
    },
    suggestions: {
      heading: "Counterparties you pay regularly",
      body:
        "Names that appear more than once in your past transactions and are not in the register. Which of these are you connected to?",
      row: "{count} transactions · {amount}",
      addAria: "Relationship type for {name}",
      add: "Add to register",
    },
    check: {
      heading: "Try a counterparty",
      body:
        "Paste a bank statement line exactly as it is; see whether it trips the register and on what basis.",
      placeholder: "January office rent - ÖZTÜRK HOLDING A.Ş.",
      try: "Try",
      matched: "matched — {relationship}.",
      basis: "Basis: {basis}",
      basisNote:
        "When this transaction enters the journal it awaits the owner's approval and the declaration.",
      noMatch: "No match in the register — this transaction proceeds through the normal flow.",
      registryEmpty: "The register is still empty.",
    },
    register: {
      heading: "Register",
      count: "{count} records",
      namePlaceholder: "Name or legal title",
      relationshipAria: "Relationship type",
      add: "Add",
      empty:
        "The register is empty. An empty register flags nothing — start from the list above or type a name.",
      matchKey: "match key:",
      taxId: "VKN/TCKN",
      removeAria: "Remove {name} from the register",
      remove: "Remove",
      footnote:
        "Removed entries are not deleted but deactivated: when a sealed period asks why something reached approval, the answer has to stand.",
    },
  },
  trVertical: {
    journalCheckFailed: "Whether approved journal entries exist could not be checked, so the sealed packet and the e-Defter are not shown. Reload the page and try again.",
    title: "TR Accounting Autopilot (L3)",
    subtitle:
      "Processes the uploaded file in a single pass — CFO analysis → THP journal entries → board presentation — and stops at a single approval gate. No automatic approval.",
    jobLabel: "Completed analysis job",
    noJobs: "No completed jobs",
    companyPlaceholder: "Company name (optional)",
    start: "Start autopilot",
    running: "Running…",
    unknownError: "Unknown error",
    reconciliation: "Reconciliation: {action}",
    ungrounded: "ungrounded",
    stages: {
      ingest: "Data Intake",
      cfo: "CFO Analysis",
      accounting: "TR Accounting (THP)",
      boardDeck: "Board Presentation",
      done: "Completed",
    },
    approval: {
      autoOk: "No approval needed — you can continue automatically",
      autoOkBody:
        "The CFO analysis, reconciliation, and journal entries are consistent. Still, a human approves the final decision.",
      waiting: "Waiting for human approval",
      queueLink: "Go to the SMMM approval queue",
    },
    pnl: {
      summary: "CFO Summary",
      revenue: "Revenue",
      grossProfit: "Gross Profit",
      ebitda: "EBITDA",
      netProfit: "Net Profit / Loss",
      transactions: "{count} transactions",
      marginLine: "Net margin: {margin} · min. confidence: {confidence}",
    },
    deck: {
      ready: "Board presentation generated",
      size: "({size} KB)",
      download: "Download",
      downloadError: "PDF could not be downloaded.",
    },
    accounting: {
      title: "TR Accounting (THP)",
      transactions: "Transactions",
      journalEntries: "Journal Entries",
      pendingApproval: "Pending Approval",
      balance: "Balance",
      balanced: "Balanced",
      unbalanced: "Unbalanced",
    },
  },
  sizeProfile: {
    title: "Your company's size",
    reason: "Why we ask: to simplify the screens and approval steps for your company.",
    safety: "This only changes the menu; it never touches your access or approval rights.",
    skip: "Not now",
    next: "Continue",
    questions: {
      outflow: "Roughly how much do you pay out each month?",
      headcount: "How many people work at the company?",
      inhouse: "Is someone in charge of bookkeeping / finance?",
    },
    yes: "Yes",
    no: "No",
    profiles: { micro: "Micro business", small: "Small business", medium: "Mid-size business" },
    suggestion: {
      title: "Our suggestion: {profile}",
      byVolume: "This suggestion is based on your monthly payments.",
      byHeadcount: "This suggestion is based on your headcount.",
      disagreement: "Your headcount points to a different profile; your monthly payments decided.",
      other: "Choose a different profile",
      confirm: "Confirm",
    },
    summary: { current: "Company size: {profile}", edit: "Change answers" },
    menu: {
      simplified: "We simplified the menu; every screen is under 'More'",
      undo: "Undo",
      restored: "The full menu is back.",
    },
    saved: "Your answers were saved.",
    error: "Could not save. Please try again.",
  },
  scale: {
    materiality: {
      title: "Approval threshold",
      intro: "Decisions above this amount go to the company's owner or admin; the ones below do not need them.",
      current: "In force now: {amount}",
      fixedNote: "A fixed amount. It has not yet been calculated for your company's size and confirmed.",
      basis: "Basis: {basis}",
      proposalTitle: "Our proposal: {amount}",
      proposalHint: "The current amount stays in force until you confirm; nothing changes by itself.",
      acknowledge: "Confirm and apply the proposal",
      own: "Enter my own amount",
      ownLabel: "Amount",
      amountFormat: "Write the amount like 50.000 or 50.000,50: a dot groups thousands, a comma starts the decimals.",
      reasonLabel: "Why (required)",
      loading: "Loading",
      loadFailed: "The approval threshold could not be read.",
      ownerOnly: "Only the company's owner can change the approval threshold. You can view it here.",
      bounds: "Must be between {min} and {max}.",
      historyTitle: "Threshold history",
      historyLine: "{date} · {who}: {from} → {to}",
      historyReason: "Why: {reason}",
      save: "Save",
      cancel: "Cancel",
      saved: "Threshold saved; it is written to the decision record.",
      stale: "The proposal changed while you were looking. Review the new one and confirm again.",
      error: "Could not be saved. Please try again.",
      safety:
        "This is only an amount threshold. Rows that cannot be read, currency, direction, account identity and reconciliation questions never look at the amount; they are always asked.",
    },
    recipients: {
      title: "Monday briefing recipients",
      toSmmm: "Also send the briefing to my accountant",
      hint: "The e-mail still goes out when the accountant releases it; this only adds the recipient.",
      suggested: "A suggestion for your company's size: let the briefing go to the accountant too.",
      noSmmm: "The company has no accountant. To send the briefing to one, first invite an accountant (smmm) under Members.",
      saved: "Your preference was saved.",
      error: "Could not be saved. Please try again.",
    },
    workload: {
      title: "What waits in your companies",
      subtitle: "Only the companies where you are the accountant. Switch into a company to see its data.",
      empty: "Nothing is waiting for you in any company right now.",
      onay: "{n} entries wait for your approval",
      close: "{month} is waiting to be closed",
      briefing: "{n} briefing e-mails wait for your release",
      switch: "Switch to company",
      nothing: "Nothing waiting",
      total: "{n} items waiting in total",
      failed: "The company list could not be read.",
    },
    selfDecision: {
      confirmApprove: "Proposer and approver are the same person: I approve",
      note: "That the proposer and the approver are the same person is written to the decision record.",
      blockedTitle: "Another owner or admin of the company must approve this proposal",
      thresholdMoved: "The proposer changed the approval threshold themselves recently.",
      waitingOther:
        "The amount is above the threshold: the proposal went to the company's other owner or admin for approval. The route keeps the old date until then.",
    },
  },
  baslangic: {
    title: "Getting started",
    subtitle:
      "The steps left before you can use the system. Each step is read from your own data; as you complete one, this page updates itself.",
    loadErrorTitle: "Could not read status",
    loadErrorFallback: "Could not read the status.",
    retry: "Try again",
    progress: {
      complete: "Setup complete",
      completeWaiting: "Setup steps done; {count} decision waiting",
      count: "{done} of {total} required steps done (the last step is optional)",
      aria: "Setup progress",
    },
    steps: {
      company: {
        title: "Company details",
        body: "Analyses and reports are issued in this company's name.",
      },
      data: {
        title: "Data",
        body: "Drop the file you exported from your accounting program, and a bank statement that has a balance column — the system works out what each file is.",
        cta: "Connect my data",
        parasutConnected: "Paraşüt connected",
        uploaded: "{count} files uploaded",
      },
      analysis: {
        title: "Your first analysis",
        body: "The analysis starts on its own once your data arrives.",
        done: "{count} analyses completed",
      },
      radar: {
        title: "Cash radar starting balance",
        body: "The radar starts from the closing balance of your bank statement, never from a guess.",
        cta: "Upload a statement with balances",
        waiting: "Shown once your first analysis is complete.",
        loading: "Reading the balance…",
        loadError: "Could not read the radar.",
        unknownTitle: "No proven bank balance yet",
        unknownBody: "None of the completed analyses holds a bank statement whose running balances chain. Upload a statement with a balance column and the radar starts from its closing balance; until then it shows movements but no cash gap.",
        known: "{amount} as of {date}",
      },
      auto: {
        title: "Let the data arrive on its own",
        body: "Files can be uploaded by hand each time, or sent to your dedicated email address, or your Paraşüt connection can be put on autopilot.",
        cta: "Set it to automatic",
        emailOn: "Email address enabled",
        parasutAuto: "Paraşüt automatic",
      },
    },
    optionalBadge: "optional",
    calculating: {
      title: "Calculating the route",
      body: "The first report usually takes a few minutes. While this page stays open it refreshes itself; if you close it, the result is here when you come back.",
    },
    ready: {
      title: "Your first report is ready",
      body: "The first analysis is complete and the cash radar starts from your real bank balance.",
      toRadar: "Open the cash radar",
      toLogbook: "Open the Logbook",
      waitingTitle: "{count} decision waiting",
      waitingBody: "The four setup steps are done. {count} decision is waiting in the approvals queue.",
      toApprovals: "Open the approvals queue",
    },
    status: {
      done: "done",
      todo: "to do",
    },
    form: {
      nameLabel: "Company name",
      namePlaceholder: "e.g. Yıldız Tekstil Ltd. Şti.",
      save: "Save",
      createError: "The company could not be created.",
    },
    analysis: {
      startingSoon: "The analysis will start shortly.",
      connectFirst: "Connect a data source first.",
      approvalTitle: "The analysis is waiting for your approval",
      confidenceLow:
        "On some lines we leave the final say to you; the result is used after your approval.",
      confidenceWith:
        "This analysis has a confidence score of {pct}%. Results below 80% are used with your approval.",
      viewResults: "Let me see the results first",
      approveAndFinish: "Approve and finish",
      confirmTitle: "Do you approve this analysis?",
      confirmBody:
        "Approving marks this analysis as complete: the results are written into the company view and other analyses start using this data. Who approved it is recorded.",
      cancel: "Cancel",
      approve: "Approve",
      approveError: "Could not approve.",
      failedTitle: "The last analysis could not be completed",
      noReason: "No reason was recorded.",
      reconnect: "Reconnect the file",
      processing: "{file} is being processed…",
    },
  },
  kurumsallasma: {
    title: "Institutionalization Index",
    subtitle:
      "Your company's institutionalization level — authority delegation, decision traceability, human oversight, process rhythm, and key-person risk — on a 0–100 scale.",
    recompute: "Recompute",
    loadError: "Could not load",
    recomputeError: "Could not compute",
    gradeLabel: "grade: {grade}",
    trend: "Trend",
    measurements: "{count} measurements · last: {date}",
    dimensions: "Dimensions",
    weightLine: "{score} · weight {weight}%",
    recommendations: "Priority steps",
  },
  pilot: {
    notOperatorTitle: "This page is not for you",
    notOperatorBody: "Pilot invitations and feedback are for Tiphys operators only. You can return to the home screen for your company's data.",
    notOperatorLink: "Back to the home screen",
    title: "Pilot Program",
    subtitle: "Invite pilot companies and read what they tell us",
    refresh: "Refresh",
    loadError: "Could not load data.",
    genericError: "Error",
    noData: "No data yet",
    npsOutOf: "/ 100 NPS",
    stats: {
      totalUsers: "Total users",
      maxUsers: "/ {max} max",
      freeSlots: "Free slots",
      pendingInvites: "Pending invites",
      usedInvites: "Used invites",
    },
    feedback: {
      summary: "Feedback summary ({count} responses)",
      npsScore: "NPS score",
      promoters: "{count} promoter",
      passives: "{count} passive",
      detractors: "{count} detractor",
      analysisQuality: "Analysis quality",
      accuracy: "Accuracy",
      usefulness: "Usefulness",
      topBenefits: "Most liked:",
      topGaps: "Most missed:",
    },
    generate: {
      heading: "Invite a pilot company",
      emailLabel: "Owner's e-mail address",
      emailPlaceholder: "name@company.com",
      companyLabel: "Company name",
      companyPlaceholder: "e.g. Kaya Textiles Inc.",
      noteLabel: "Note (optional, only you see it)",
      notePlaceholder: "e.g. introduced by the accountant",
      submit: "Send invitation",
      sent: "Invitation sent to {email}.",
    },
    invites: {
      heading: "Invitations ({count})",
      used: "Used",
      expired: "Expired",
      legacy: "Old invitation (cannot be used)",
      copyLink: "Copy link",
      revoke: "Revoke",
    },
    recent: {
      heading: "Recent feedback ({count})",
      npsBadge: "NPS {score}",
    },
    empty: {
      heading: "Pilot program has not started",
      body: "Invite a pilot company with the form above.",
    },
    radarBacktest: {
      heading: "4-Week Radar Backtesting",
      subheading: "Forecast accuracy requires a stored historical radar forecast and a proven realized balance",
      projected: "Projected Balance",
      actual: "Actual Proven Balance",
      variance: "Variance",
      variancePct: "Variance %",
      accuracyTier: "Accuracy Tier",
      noActual: "No actual ledger entries available yet for target date",
      noForecastSnapshot: "No stored forecast",
      tierHigh: "High Accuracy (≤ 10% variance)",
      tierModerate: "Moderate Accuracy (10-25% variance)",
      tierLow: "Low Accuracy (> 25% variance)",
      tierNoActual: "No Actual Data",
      tierNoForecastSnapshot: "No Forecast Snapshot",
      tierZeroActual: "Percentage Undefined at Zero Balance",
    },
    decisionMetrics: {
      heading: "Answers to the Monday briefing",
      subheading: "What company owners answered to the briefing's recommended action, all companies together. \"Done\" is the owner's own word; no bank line has confirmed it.",
      answered: "Answered",
      answeringCompanies: "from {count} companies",
      adoptionRate: "Done",
      dismissalRate: "Not needed",
      adopted: "Done",
      deferred: "Postponed",
      dismissed: "Not needed",
    },
  },
  settingsAlerts: {
    title: "Alert settings",
    subtitle: "Route SLA breaches and critical agent alerts to Slack or email.",
    enable: "Enable outbound alerts",
    enableHint:
      "When off, alerts are not sent to Slack, e-mail or WhatsApp, critical ones included. In-app notifications stay visible. The Monday briefing e-mail and connection tests are not affected. A message already queued may still be sent.",
    slackLabel: "Slack webhook URL",
    slackPlaceholder: "https://hooks.slack.com/services/…",
    emailLabel: "Email recipients (comma-separated)",
    emailPlaceholder: "ops@company.com",
    save: "Save",
    saving: "Saving…",
    saved: "Alert preferences saved.",
    savedLocal:
      "Saved locally (API unavailable). Configure SMTP/Slack in backend for delivery.",
    saveFailed: "Save failed",
  },
  settingsWorkspace: {
    title: "Company settings",
    subtitle: "Manage your organization and its members",
    advanced: "Advanced settings",
    loading: "Loading…",
    createWorkspace: "Create a company →",
    planBadge: "{plan} plan",
    planUnknown: "Plan could not be read",
    memberCount: "{count} / {max} members",
    roles: {
      owner: "Owner",
      admin: "Admin",
      cfo: "CFO",
      analyst: "Analyst",
      viewer: "Viewer",
      smmm: "Accountant",
    },
    errors: {
      noWorkspace: "You are not a member of a company yet.",
      loadFailed: "An error occurred while loading data.",
      generic: "An error occurred.",
      inviteFailed: "The invite could not be sent.",
    },
    locale: {
      title: "Locale & Regional Packs",
      subtitle: "Currency, language, and country packs (e.g. Turkey SMMM / e-Fatura).",
      localeLabel: "Locale",
      currencyLabel: "Base currency",
      countryLabel: "Country",
      trPackTitle: "Turkey regional pack",
      trPackBody: "Enables THP CoA, SMMM approval queue, and e-Fatura flows.",
      focusTitle: "Focused menu",
      focusBody: "While on, only the cash-flow screens are shown: connect documents, ledger, cash and settings. Experimental screens are not in the menu and, even when opened by address, are closed in the pilot; they open when you turn this off.",
      save: "Save locale",
      saved: "Saved",
      saveFailed: "Save failed.",
    },
    localeOptions: {
      "en-US": "English (US)",
      "en-GB": "English (UK)",
      "tr-TR": "Türkçe",
      "de-DE": "Deutsch",
    },
    countries: {
      US: "United States",
      GB: "United Kingdom",
      TR: "Türkiye",
      DE: "Germany",
      AE: "UAE",
      SG: "Singapore",
    },
    semantic: {
      title: "Semantic company model",
      subtitle: "Reproject canonical metrics and decision brief from agent results + transactions.",
      rebuild: "Rebuild semantic model",
      rebuilt: "Rebuilt {count} metrics for {period}.",
      rebuildFailed: "Rebuild failed",
    },
    alerts: {
      loading: "Loading alert settings…",
      title: "Alert & notification settings",
      slack: {
        title: "Slack integration",
        body: "Send critical alerts and daily digests to your Slack channel.",
        howto: "How do I get a webhook URL?",
        webhookLabel: "Webhook URL",
        webhookPlaceholder: "https://hooks.slack.com/services/T.../B.../...",
        channelLabel: "Channel (optional)",
        channelPlaceholder: "#finance-alerts",
        test: "Send test message",
        testSent: "Test message sent!",
        testFailed: "Slack test failed — check the webhook URL.",
      },
      email: {
        label: "Email recipients",
        placeholder: "cfo@sirket.com, ceo@sirket.com",
        hint: "Separate multiple addresses with commas.",
      },
      severity: {
        label: "Minimum alert severity",
        info: "Info",
        warning: "Warning",
        critical: "Critical",
        hint: "Alerts below this level do not create notifications.",
      },
      digest: {
        title: "Daily digest",
        body: "A summary of all alerts is sent every morning at 07:00 UTC (10:00 Istanbul time).",
      },
      save: "Save",
      saved: "Saved",
      saveFailed: "Save failed.",
    },
    members: {
      title: "Members ({count})",
      empty: "No members yet.",
      removeAria: "Remove {email}",
    },
    invite: {
      title: "Invite member",
      placeholder: "user@company.com",
      button: "Send invite",
      hint: "The invitation is sent by e-mail and is valid for 7 days. The person opens the link to create their account or sign in.",
      roleLabel: "Role",
      sent: "The invitation to {email} is queued and goes out in a moment.",
      notSent: "The invitation was saved but the e-mail could not be sent; check the e-mail settings and send it again.",
    },
    pendingInvites: {
      title: "Pending invites ({count})",
      expiresAt: "{role} · until {date}",
      copyAria: "Copy link",
      cancelAria: "Cancel invite",
    },
    roleDescriptions: {
      owner: "Manages everything: members, the authority matrix, payment-plan approvals and deleting the company.",
      admin: "Manages members and settings; approves payment-plan changes and actions. Cannot appoint an owner or an admin.",
      cfo: "Edits data and the ledger, runs analyses, proposes payment dates; does not approve or manage members.",
      smmm: "The company's accountant: approves or corrects entries, closes the month, releases the briefing. Advises on payment dates, does not propose them.",
      analyst: "Uploads data, runs analyses, proposes payment dates; does not change the ledger.",
      viewer: "Only looks; changes nothing.",
    },
  },
  tetikler: {
    title: "Trigger engine",
    subtitle:
      "When an event arrives and a condition holds, an action runs on its own. Rules are org-scoped and every evaluation is written to the audit log.",
    refresh: "Refresh",
    loading: "Loading triggers…",
    newRule: "New rule",
    editRule: "Edit rule",
    formName: "Rule name",
    formNamePlaceholder: "e.g. runway drops below 3 months",
    formEvents: "Event types",
    eventKinds: {
      jobCompleted: { label: "Analysis completed", hint: "When an analysis finishes; the condition reads that analysis's metrics." },
      txArrived: { label: "Transactions arrived", hint: "When new transactions land; the condition reads the company's latest metrics." },
      anomalyDetected: { label: "Anomaly detected", hint: "When a scan finds new anomalies; the same findings on a rescan do not fire again." },
      schedule: { label: "Daily check", hint: "Once a day (UTC); the condition reads the company's latest metrics." },
    },
    formCondition: "Condition",
    formConditionPlaceholder:
      '{"metric": "finance.runway_months", "op": "lt", "value": 3}',
    simpleEditor: "Switch to JSON editor",
    jsonEditor: "Back to simple editor",
    formAction: "Action",
    formCooldown: "Cooldown (min)",
    formParams: "Action params (JSON)",
    formParamsPlaceholder:
      '{"severity": "critical"}',
    formEnabled: "Enabled",
    submitCreate: "Create",
    submitSaving: "Saving…",
    submitUpdate: "Update",
    cancel: "Cancel",
    dryRunTitle: "Condition test (dry-run)",
    dryRunSubtitle:
      "Evaluate a condition against sample metric values. No action runs, nothing is written.",
    dryRunCondition: "Condition (JSON)",
    dryRunConditionPlaceholder:
      '{"metric": "finance.runway_months", "op": "lt", "value": 3}',
    dryRunValues: "Sample values (JSON)",
    dryRunButton: "Test",
    dryRunBusy: "Evaluating…",
    dryRunYes: "Would fire",
    dryRunNo: "Would not fire",
    dryRunUnknownMetrics:
      "Metrics missing from the catalog: {list} — a live run of this rule would sit at “condition false” forever.",
    dryRunLoadAria: "Load condition into the tester",
    rulesHeading: "Rules ({count})",
    rulesHeadingNoCount: "Rules",
    rulesEmpty: "No rules yet. Create your first one with the form above.",
    colName: "Name",
    colEvents: "Events",
    colAction: "Action",
    colCooldown: "Cooldown",
    colEnabled: "Enabled",
    colLog: "",
    cooldownUnit: "{count} min",
    toggleEnable: "Disable",
    toggleDisable: "Enable",
    editAria: "Edit",
    deleteAria: "Delete",
    logAria: "Audit log",
    logFiltered: "filtered: {name}",
    logClearFilter: "Clear filter",
    logHeading: "Audit log",
    logFilteredHeading: "Audit log ({filter})",
    logEmpty: "No evaluations yet. Entries accumulate as events are processed.",
    colTime: "Time",
    colRule: "Rule",
    colEvent: "Event",
    colStatus: "Outcome",
    colDetail: "Detail",
    statusFired: "Fired",
    statusCooldown: "Cooling down",
    statusConditionFalse: "Condition not met",
    statusDuplicate: "Duplicate event",
    statusError: "Error",
    catalogHint: "{metrics} metrics, {scenarios} cascade scenarios defined.",
    errNameRequired: "Rule name is required.",
    errEventsRequired: "Pick at least one event type.",
    errConditionJson: "Condition JSON is not valid.",
    errParamsJson: "Action params JSON is not valid.",
    errValuesJson: "Sample values JSON is not valid.",
    errGeneric: "Something went wrong.",
    confirmDelete: "Delete the “{name}” rule? Its audit history is kept.",
    updated: "“{name}” updated.",
    created: "“{name}” created.",
    deleted: "“{name}” deleted.",
  },
  brandLanding: {
    skip: "Skip to content",
    homeLabel: "home",
    navLabel: "Main menu",
    nav: { product: "Product", how: "How it works", trust: "Where figures come from", faq: "FAQ", login: "Log in" },
    hero: {
      eyebrow: "Cash tracking for small businesses · Pilot",
      titleBefore: "This week, ",
      titleEm: "who do you pay",
      titleAfter: " and who pays you?",
      tagline: "Start the week knowing where you stand.",
      lead:
        "Upload your bank statement and your open-invoice list. See the week's payments, the money you expect and the customers who are late on one screen. " +
        "Know whom to call first, with the reminder already written.",
      primary: "Sign up with an invitation",
      primaryOpen: "Sign up",
      secondary: "See the screens",
      sources: ["Bank statement (Excel, CSV, MT940)", "Open-invoice list", "e-Invoice / e-Archive XML"],
      sceneLabel:
        "An Aegean ship with an orange sail full of wind, rising and heeling on a choppy sea; " +
        "a small statue on a distant rock on the horizon.",
    },
    product: {
      eyebrow: "Four screens",
      title: "What do you see on Monday morning?",
      lead: "The company and the figures are samples. Click the tabs to look around.",
      tablistLabel: "Product screens",
      sample: "Sample",
    },
    tabs: {
      hafta: {
        label: "This week",
        path: "app / this-week",
        title: "The week's payments and collections",
        body: "Whom do you pay, on which day, and how much? What do you expect from whom? It is all on one page. If a figure looks odd, you can check which line of which file it came from.",
        bullets: ["Payments and collections side by side", "Lira and foreign currency kept apart"],
      },
      eksik: {
        label: "Questions for you",
        path: "app / held-records",
        title: "It asks about lines it cannot read",
        body: "If an amount or a date on your statement cannot be read, Tiphys leaves the line out of the totals and asks you. You correct or accept it, and the figures follow.",
        bullets: ["A doubtful line does not distort the total", "Accept, correct or reject"],
      },
      musteri: {
        label: "Late customer",
        path: "app / customers",
        title: "Your reminder is already written",
        body: "A short, polite message is prepared for an overdue receivable. You read it, change it if you like, and send it yourself. If the customer gave you a payment date, you note that too.",
        bullets: ["Whom you called and who promised what date, on record", "No message goes out unless you send it"],
      },
      ozet: {
        label: "Weekly summary",
        path: "app / reports",
        title: "For your partner, your bank, your accountant",
        body: "Print the week's summary. Hide customer and supplier names if you like. Give your accountant an Excel pack every month.",
        bullets: ["Names can be hidden", "Monthly Excel pack for the accountant"],
      },
    },
    panels: {
      week: {
        date: "This week · Örnek Ticaret A.Ş.",
        payTitle: "To pay",
        pay: [
          { name: "Salaries", due: "Friday", amount: "₺96,000" },
          { name: "Alfa Supply", due: "Tuesday", amount: "₺38,500" },
          { name: "Rent", due: "Thursday", amount: "₺12,000" },
        ],
        collectTitle: "To collect",
        collect: [
          { name: "Beta Logistics", due: "10 days overdue", amount: "₺42,800" },
          { name: "Gama Construction", due: "Wednesday", amount: "₺27,300" },
        ],
        otherCurrency: { name: "Delta GmbH", due: "Thursday", amount: "$4,200", note: "Not converted, not added" },
        leftOutTitle: "Not counted",
        leftOut: "1 invoice has no due date, so it is not clear which week it belongs to.",
      },
      missing: {
        title: "Records waiting for your review",
        rows: [
          { what: "Blocked-amount line", why: "balance column is empty" },
          { what: "Refund", why: "amount is 0.00" },
          { what: "12 November movement", why: "does not match the balance" },
        ],
        actions: ["Accept as it is", "Correct and accept", "Reject"],
        note: "These records are in no total.",
      },
      customer: {
        title: "Beta Logistics",
        overdue: "10 days overdue · ₺42,800",
        marks: ["I called", "I reminded"],
        promise: "Promised date: none",
        draftTitle: "Reminder draft",
        draft: "Hello, could you share the payment date for our overdue receivable of ₺42,800?",
        missingTitle: "Not in the records",
        missingItems: ["Invoice number", "Dispute status", "Recipient e-mail"],
        notSent: "Tiphys sends no message.",
      },
      summary: {
        paper: "Weekly summary",
        hideNames: "Hide customer and supplier names",
        lines: [
          { k: "To pay", v: "₺146,500" },
          { k: "To collect", v: "₺70,100" },
        ],
        unknownsTitle: "What this summary does not hold, and what is unknown",
        unknowns: ["1 invoice with no due date", "3 held bank lines"],
        archive: "Monthly accountant pack",
        file: "Excel",
      },
    },
    how: { eyebrow: "How it works", title: "Your week, ready in three steps" },
    steps: [
      { n: "01 · Upload", title: "Drop your files", body: "The statement from your bank and your open-invoice list are enough. You see what was read first; it is saved once you approve." },
      { n: "02 · Answer", title: "Answer any questions", body: "Bank movements are matched with your open invoices. If a line is still unclear, you are asked about it." },
      { n: "03 · Start", title: "See your week", body: "Payments, collections and customers to call, on one screen. You decide where to start." },
    ],
    trust: {
      titleBefore: "You can see ",
      titleEm: "where every figure comes from",
      titleAfter: ".",
    },
    pillars: [
      { title: "Traceable to the file", body: "For any amount on screen, you can check which line of which file it came from." },
      { title: "Nothing unclear is hidden", body: "An invoice with no due date or a line that cannot be read is shown separately, not mixed into a total. Estimated amounts are marked as estimates." },
      { title: "You have the last word", body: "Tiphys makes no payments and sends no messages. You decide, and the decision is on record." },
    ],
    faq: {
      title: "Frequently asked",
      items: [
        {
          q: "I already have accounting software and an accountant. What does Tiphys add?",
          a: "Keep both. Your software holds invoices and the ledger, your accountant files your returns. Tiphys puts bank movements next to your open invoices and shows whom you pay this week and whom to call.",
        },
        {
          q: "Isn't uploading a statement every week a chore?",
          a: "You download and upload one file a week: Excel, CSV or MT940. We do not connect to your bank or ask for your password. Every bank's file is different, so we go through your first one together.",
        },
        {
          q: "What if a figure is wrong?",
          a: "You can check the file and the line behind the amount. If your statement has a balance column, Tiphys also checks the lines against the balance; it does not correct a line that does not fit, it asks you.",
        },
        {
          q: "What happens to my data?",
          a: "You upload the files yourself; we do not ask for your bank password or access to your account. You can invite your accountant with view-only access. The tools to delete your account and your company's data are on the “Data and privacy” screen. We do not say “KVKK compliant”: that needs a lawyer's assessment, and it has not been done yet.",
        },
        {
          q: "Does an AI decide?",
          a: "No. Figures come from arithmetic and you make the decisions. AI features run only if the person who set up the system turns them on; with them off, your company data is sent to no model and you still get the figures.",
        },
        {
          q: "What does it cost?",
          a: "Free during the pilot. There is no paid plan yet. We do not promise it stays free afterwards, but we will not move you to a paid plan without asking.",
        },
      ],
    },
    close: {
      title: "Let's look at your first file together.",
      note: "For now we take people into the pilot by invitation. If you have an invitation link, you can open your account.",
      cta: "Sign up with an invitation",
      ctaOpen: "Sign up",
      noteOpen: "Open your account in a few minutes, then upload your bank statement and your open-invoice list.",
      demo: "Try the demo",
    },
    footer: { sample: "The company, names and figures on the screens are samples and fictional" },
  },
  figureParts: {
    incomeCash: "{amount} came into the bank",
    incomeOpen: "{amount} not yet collected",
    expenseCash: "{amount} paid",
    expenseOpen: "{amount} not yet paid",
    book: "{amount} from the books",
    unknown: "{amount} invoiced, not known whether paid",
    twice: "Up to {amount} of this may be counted twice: for {names} there is both an invoice and a later bank line, and they are not tied together. The figure is unchanged.",
    proposedIncome: "{amount} of the not-yet-collected part may already have been collected, according to a matching question waiting for your answer (in the matching section of this card). The total does not change.",
    proposedExpense: "{amount} of the not-yet-paid part may already have been paid, according to a matching question waiting for your answer (in the matching section of this card). The total does not change.",
  },
  otherCurrency: {
    notConverted: "Also: {amounts}, not converted to {base}.",
    revenueOf: "{amount} revenue",
    expenseOf: "{amount} expenses",
    inOf: "{amount} in",
    outOf: "{amount} out",
    ratiosNote: "Margins and changes use {base} amounts only.",
    assumed: "{n} of these rows have an assumed currency.",
    unconfirmed: "The company currency is not confirmed yet; the figures are in {base}.",
    chooseTitle: "The company currency is not chosen yet",
    chooseBody: "There is more than one currency and none is confirmed, so no single total is shown.",
    chooseBodyShown: "More than one currency is present and none is confirmed. The amounts on this page are {base} records only; other currencies are never added to any total and are listed separately.",
    confirmLink: "Confirm the currency",
    confirmByOwner: "The company currency is confirmed by the company owner or an administrator.",
    leftOut: "{n} foreign-currency transactions are not included ({currencies}).",
    perCurrency: "Totals by currency",
    unknown: "currency unknown",
    dominantCaption: "The figures below are in {currency} only; other currencies are not included.",
    journalLeftOut: "{n} foreign-currency entries are not in this export ({currencies}).",
  },
  heldRows: {
    title: "Rows waiting for your review",
    subtitle: "The system does not write a row it is unsure of into your books, and does not guess. These rows are in no total; they wait for your decision.",
    empty: "No rows are waiting for review.",
    failed: "Waiting rows could not be read.",
    actionFailed: "Your decision could not be saved. Try again.",
    linkWaiting: "{count} rows are waiting for your review",
    figuresIncomplete: "The figures here are incomplete: the records waiting for your answer are in no total.",
    linkJob: "{count} rows from this upload are waiting for your review",
    from: "Source document",
    release: "Accept as is",
    openingIsDeposit: "Real deposit",
    openingIsWithdrawal: "Real withdrawal",
    openingIsMovement: "Real movement",
    openingIsBalance: "Opening balance (not a movement)",
    openingLooks: "Looks like a carried-over balance row",
    summaryLooks: "Looks like a total row",
    summaryIsTotal: "Total row (not a movement)",
    summaryEvidence: {
      name: "Its name is the name of a total or summary row.",
      adjacent: "Its amount equals the sum of the {count} rows next to it.",
      same_direction: "Its amount equals the sum of the other {count} rows in the same direction.",
      net: "Its amount equals the net sum of the other {count} rows.",
    },
    correct: "Correct and accept",
    reject: "Reject",
    save: "Correct and accept",
    cancel: "Cancel",
    releaseGroup: "Accept the whole group",
    blocked: "Correct the missing information first.",
    direction: "Direction",
    income: "Income",
    expense: "Expense",
    currency: "Currency",
    date: "Date",
    amount: "Amount",
    amountExample: "E.g. 1.500,50",
    amountInvalid: "Write the amount like 1.500,50: a dot groups thousands, a comma starts the decimals. Nothing was sent.",
    unknownAmount: "no amount",
    unknownDate: "no date",
    unknownDirection: "no direction",
    unknownCurrency: "no currency",
    currencyTitle: "What is your company's currency?",
    currencyBody: "Some documents do not state a currency. If you confirm the company currency, only the rows waiting for that reason, in files that mention no other currency, are released, marked as assumed.",
    fileCurrency: {
      title: "Are these {count} rows {code}?",
      body: "The file {file} does not state a currency and we do not guess. If you say yes, all {count} rows are accepted together as {code}; the decision is recorded in your name.",
      noCompanyChange: "It does not change the company currency.",
      companyOffer: "Make my company currency {code} too",
      companyOfferHint: "If you tick it, your company currency also becomes {code}, and that is recorded in your name too. If you leave it unticked, only the rows of this file are accepted.",
      bodyMentioned: "The file {file} mentions {code} next to the rows but does not write it on every row. If you say yes, all {count} rows are accepted together as {code}; the decision is recorded in your name.",
      yes: "Yes, all {count} rows are {code}",
      other: "A different currency",
      otherLabel: "Currency",
      otherYes: "Confirm this currency",
      pickTitle: "What currency are the {count} rows of this file in?",
      mixed: "The file {file} mentions more than one currency ({codes}). One answer cannot cover it; correct the rows one by one below.",
      failed: "The answer could not be saved. No row changed; try again.",
    },
    currencyGroups: {
      intro: "The file {file} seems to hold more than one account, and it does not say which currency each row is in. We do not guess: choose the currency for each section yourself. Your choice applies to all rows of that section together and is recorded in your name. Until you choose, no amount changes.",
      groupTitle: "Section {no}",
      groupTitleNamed: "Section {no}: {title}",
      meta: "{count} rows, {from} to {to}",
      metaNoDates: "{count} rows",
      codePlaceholder: "the currency you choose",
      firstRows: "First rows:",
      chooseLabel: "Currency of this section",
      choosePlaceholder: "Choose",
      otherOption: "Another currency",
      otherLabel: "Three-letter code (for example CHF)",
      yes: "Yes, all {count} rows are {code}",
      separate: "Each section is a separate account; different currencies are never added together.",
      wholeFile: "We could not tell the accounts in this file apart. The currency you choose applies to ALL {count} rows of the file: every row will get the same currency.",
      wholeYes: "Yes, all {count} rows of the file are {code}",
      notChecked: "Balances could not confirm this choice. It is your decision.",
      cannotNow: "This section cannot be answered in one go for now. Its rows keep waiting; you can answer them one by one below.",
      done: "{count} rows were accepted as {code}; the figures now include them.",
      recordedWaiting: "Your choice of {code} for {count} rows is recorded. The figures have not changed yet: {left} more rows of this file are still waiting for an answer. When all are answered the file is added to the ledger and the figures update.",
      recordedOther: "Your choice of {code} for {count} rows is recorded. The figures have not changed yet: this file is waiting for another approval; the figures update when the file is complete.",
      undo: "Take back",
      undone: "The answer was taken back; the rows are being asked again.",
      failed: "The answer could not be saved. No row changed; try again.",
      undoFailed: "The answer could not be taken back. Nothing changed.",
    },
    currencyConfirm: "Confirm",
    currencyConfirmed: "Currency confirmed; waiting rows were released.",
    reasons: {
      confidence_unknown: "confidence unknown",
      confidence_low: "low confidence",
      currency_unknown: "currency unknown",
      currency_unreadable: "currency stated but unreadable",
      direction_unknown: "direction unclear",
      amount_unreadable: "amount unreadable",
      date_unreadable: "date unreadable",
      date_ambiguous: "date ambiguous (day/month order)",
      sheet_conflict: "file holds several accounts/currencies or overlapping sheets",
      due_date_unreadable: "due date unreadable",
      document_held_together: "another row of the same document is waiting",
      direction_file_unknown: "direction unclear",
      summary_suspect: "Is this row a total, or a real movement?",
      opening_or_deposit: "Is this row the opening balance carried over, or a real deposit?",
      opening_or_withdrawal: "Is this row the opening balance carried over, or a real payment?",
      opening_or_movement: "Is this row the opening balance carried over, or a real movement?",
      balance_mismatch: "does not reconcile with the balance",
      line_unreadable: "line could not be read",
      unknown: "needs a look",
      amount_uncertain: "amount uncertain",
      amount_zero: "amount is zero",
      malformed_row: "columns may be misaligned",
      balance_outside_chain: "row outside the balance chain",
      balance_chain_start: "first row of the statement: there is no earlier balance to compare it with, so we could not confirm whether it is money in or out. You can pick in or out and accept it, or reject the row.",
    },
    fileTitle: "Which way do the amounts in this statement go?",
    fileBodyNoSignal: "This file has no column or sign that says whether money came in or went out, and the balance column was not enough to tell. We do not guess. You can correct the rows one by one, or upload a file where the direction is clear. If the file really holds only one kind, say so below.",
    fileBodyBalance: "The direction we read from the Debit/Credit columns and the direction the balance column shows are the opposite of each other. We cannot know which is right and we do not flip it ourselves; your one answer applies to every row of the file.",
    fileBodyConvention: "Some banks write the money that left your account under \"Debit\", others the money that came in. This file has no balance column we could check it against, so we do not know which it is. Your one answer applies to every row of the file.",
    fileBodyInconclusive: "The numbers in the balance column match the amounts in only some of the rows, so we could not confirm with confidence whether any row is money in or out. The file may mix several accounts or currencies; if it does not say which row belongs to which, we cannot check the balance. You can correct the rows one by one, or upload a file with an account or currency column.",
    fileConventionQuestion: "In this statement, is \"{label}\" money going OUT of your account?",
    openTitle: "In this list of open invoices, who pays whom?",
    openQuestionColumn: "In this list, is the \"{label}\" column an amount that is owed to you, or an amount you have to pay?",
    openQuestionValue: "In this list, are the rows marked \"{label}\" amounts owed to you, or amounts you have to pay?",
    openQuestionPlain: "In this list, are the amounts owed to you, or amounts you have to pay?",
    openQuestionAll: "In this list, are all the amounts owed to you, or are they all amounts you have to pay?",
    openBody: "The file does not say whose books \"credit\" and \"debit\" are written from, and the system does not guess. Your answer applies to every row of the file. Until you answer, these invoices are not in your open-invoice list or in this week's collections and payments.",
    openExampleColumn: "An example from the file: {name}, {amount} in the \"{word}\" column",
    openExampleValue: "An example from the file: {name}, {amount}, marked \"{word}\"",
    openAsRead: "\"{in}\" is owed to me",
    openAsReadBoth: "\"{in}\" is owed to me, \"{out}\" is what I have to pay",
    openInverted: "\"{in}\" is what I have to pay",
    openInvertedBoth: "\"{in}\" is what I have to pay, \"{out}\" is owed to me",
    openAllIn: "All of it is owed to me",
    openAllOut: "All of it is what I have to pay",
    openReceivable: "receivable",
    openPayable: "payable",
    openSignQuestion: "In this list, are positive amounts owed to you (receivable) and negative amounts what you owe (payable)?",
    openSignReading: "If positive is receivable: {inIncome} receivable, {inExpense} payable. If reversed: {outIncome} receivable, {outExpense} payable.",
    openSignBody: "The amounts carry a minus or plus sign, but nothing in the list shows what the sign means. The system does not guess. Your answer applies to the rows of this list only; currencies are totalled separately, never converted.",
    openSignBodyUniform: "Every amount in this list has the same sign and no column says whether it is owed to you or by you. The system does not guess. Currencies are totalled separately, never converted.",
    openSignOptions: {
      sign_correct: "Yes: positive = owed to me (receivable), negative = I owe (payable)",
      sign_inverted: "No, reversed: positive = I owe (payable), negative = owed to me (receivable)",
      only_income: "All owed to me (receivable)",
      only_expense: "All I owe (payable)",
    },
    openNotRemembered: "Your answer applies to this file only; the next list asks again.",
    fileConventionMapping: "Read as: {mapping}",
    fileBodySign: "The amounts carry a minus or plus sign, but nothing says whether minus means money out or in: an expense list with a few reversals looks exactly like a statement that is mostly deposits. We do not guess. Your one answer applies to every row of the file and, if you choose, to later files of this format.",
    fileNoAccount: "This file does not say which bank account it is from; the answer applies to this file and cannot be remembered for the format.",
    fileRememberDenied: "Remembering this answer for the format needs an owner, admin or the accountant.",
    fileRows: "{count} rows waiting",
    fileColumns: "Detected columns",
    fileSamples: "Sample rows",
    fileRemember: "Remember my answer for this statement format",
    fileRoles: {
      date: "date",
      description: "description",
      amount: "amount",
      debit: "debit",
      credit: "credit",
      direction: "direction",
      balance: "balance",
    },
    fileOptions: {
      only_income: "This file holds only money in (income)",
      only_expense: "This file holds only money out (expense)",
      as_read: "Yes, as the columns say",
      balance: "As the balance shows",
      sign_correct: "The signs are right: minus = money out, plus = money in",
      inverted: "No, the opposite",
      mixed: "I will correct the rows one by one",
      sign_inverted: "No, the opposite: plus = money out (expense), minus = money in or a reversal",
    },
    mappingsTitle: "Remembered statement directions",
    mappingUnnamed: "Statement format with no recorded name",
    mappingsBody: "Statements in the same format are read with this answer and not asked again. If you remove it, the next upload asks again.",
    mappingsEmpty: "No statement direction is remembered. When you choose to remember one it is listed here, and you can forget it at any time.",
    mappingsFailed: "The remembered statement directions could not be read.",
    mappingsLoading: "Loading",
    mappingsLink: "Remembered answers and standing rules",
    mappingRevoke: "Forget",
    assumedCurrency: "assumed",
    ingestRead: "{read} rows read: {saved} processed, {held} waiting for your decision, {skipped} summary lines skipped",
    ingestReadAdded: "{read} rows read: {saved} rows entered the totals, {held} waiting for your decision, {skipped} summary lines skipped",
    ingestReadAdding: "{read} rows read: {saved} rows being added to the totals, {held} waiting for your decision, {skipped} summary lines skipped",
    ingestReadApproval: "{read} rows read: {saved} rows wait for your approval and are in no total yet, {held} waiting for your decision, {skipped} summary lines skipped",
    ingestWhereApprove: "They are approved on the Approvals page.",
    ingestDuplicatesWaiting: "{count} rows may have been uploaded before: not in the totals, waiting for your decision on the Approvals page with one question.",
    ingestEarlierSetAside: "{count} row(s) counted as income or expense by an earlier reading of this file were taken out of the totals: they look like a carried-over balance or a total. The earlier record was not deleted; if you say it is real, it counts again.",
    ingestEarlierKept: "{count} row(s) counted by an earlier reading look like a carried-over balance or a total but stay in the totals: their month is closed or a decision rests on them. Please check.",
    ingestAlready: "{count} rows were already recorded; they were not counted a second time.",
    ingestCurrencyAssumed: "The file does not state a currency; the company currency {code} was assumed for {count} rows. Those rows are marked as assumed in the transaction list.",
    ingestTransfers: "{count} transfer/closing postings skipped",
    ingestSkippedTitle: "Skipped summary lines",
    ingestLost: "{count} rows could not be accounted for; please review the file.",
    ingestFallback: "This file could not be read in the expected format; another reader was used.",
    ingestBalanceVerified: "Verified against the running balance.",
    ingestBalancePartial: "{verified} rows verified against the running balance; {held} rows wait for your decision.",
    ingestBalanceUnverified: "Not verified against the balance: the rows could not be checked with the running balance.",
    ingestPagesTitle: "Pages not read",
    ingestPagesHeld: "Rows may be missing from this file, so it waits for your review.",
    fileSignQuestion: "In this file, are minus amounts money out and plus amounts money in?",
    fileSignReading: "If minus is out: {inIncome} in, {inExpense} out. If it is the opposite: {outIncome} in, {outExpense} out.",
    fileBodySignUniform: "Every amount in this file has the same sign, and there is no column or balance that says whether money came in or went out. We do not guess; if the file really holds only one kind, say so below.",
    ingestOutsideChain: "{count} rows have no balance and sit outside the balance chain; they wait for your decision and the chain does not vouch for them.",
    filePreviousAnswer: "In an earlier file with the same headers ({source}) you answered: \"{answer}\". Is that true for this file too? Nothing says it is the same source, so it was not applied.",
    fileConfirm: "Yes, same as before",
    fileStanding: "Files with these headers and no account named are always like this (a standing rule you can forget later)",
    mappingStanding: "standing rule for files with no account named",
    mappingFlagged: "A balance chain overrode this answer",
    fileSuggested: "A single balance step supports this reading. It is pre-selected as a suggestion, not a proof: please confirm.",
  },
  settlementNotice: {
    assumedTitle: "Invoices I counted as paid",
    assumedBody: "I matched these invoices to a bank movement and counted them as paid; nobody confirmed it. If it is wrong, take it back: the invoice opens again and returns to the radar.",
    assumedRow: "{who} · {amount} {kind}",
    kindReceivable: "receivable",
    kindPayable: "payable",
    bankLine: "Bank movement of {date}",
    basisInvoiceNumber: "The invoice number and the exact amount matched",
    basisCounterparty: "The name and the exact amount matched, and this was the only invoice of that amount",
    undo: "Take back, not paid",
    undone: "Taken back: the invoice is open again.",
    undoFailed: "Could not take it back; refresh the page and try again.",
    matchedTitle: "A payment matched in the bank: please confirm",
    matchedRow: "{who} · {amount} {kind} · bank movement {date}",
    matchedLink: "Confirm or reject the matches",
  },
  inviteLink: {
    createdNotSent: "The invitation was created; the e-mail could not be sent.",
    passItOn: "Pass the link on yourself:",
    copy: "Copy",
    copied: "Copied.",
    copyFailed: "Could not copy; select the link and copy it.",
    linkLabel: "Invitation link",
  },
  inviteOnly: {
    title: "Tiphys is currently available by invitation only",
    body: "New accounts are opened only through an invitation link. If you have an invitation, open the link in your e-mail.",
    contact: "To ask for an invitation: {contact}",
    noContact: "To ask for an invitation, talk to the person who gave you this address.",
    signIn: "Already have an account? Sign in",
  },
  pilotInvite: {
    title: "Open your company",
    loading: "Checking the invitation…",
    loadFailed: "The invitation could not be read. Check your link and try again.",
    invitedTo: "You are invited for {company}. You will be its owner and can invite your team afterwards.",
    forAddress: "This invitation is for {email}.",
    addressFromInvite: "This address came with the invitation; ask for a new invitation with the right address.",
    fullName: "Full name",
    password: "Password",
    passwordHint: "At least 8 characters",
    submit: "Create account and open the company",
    submitting: "Creating…",
    failed: "Sign-up could not be completed.",
    unknownTitle: "This invitation was not found",
    unknownBody: "The link is incomplete, wrong or the invitation was cancelled. Ask the sender for a new one.",
    expiredTitle: "The invitation has expired",
    expiredBody: "Ask the sender for a new one.",
    usedTitle: "This invitation was already used",
    usedBody: "You can sign in with your account.",
    closedBody: "Tiphys is not accepting new companies right now.",
    signIn: "Sign in",
  },
  acceptInvite: {
    title: "Join the invitation",
    loading: "Checking the invitation…",
    loadFailed: "The invitation could not be read. Check your link and try again.",
    invitedTo: "You are invited to {org} as {role}.",
    forAddress: "This invitation is for {email}.",
    states: {
      unknownTitle: "This invitation was not found",
      unknownBody: "The link is incomplete or wrong, or the invitation was cancelled. Ask the person who invited you for a new one.",
      expiredTitle: "This invitation has expired",
      expiredBody: "Invitations last 7 days. Ask the person who invited you for a new one.",
      usedTitle: "This invitation was already used",
      usedBody: "Someone already joined with this link. Sign in with your account and switch to the company.",
      signIn: "Sign in",
    },
    wrongAccount: {
      title: "This invitation is for another account",
      body: "You are signed in as {current}; the invitation is for {email}. Sign out and continue with that address's account.",
      signOut: "Sign out and continue",
    },
    existing: {
      lead: "You already have an account at this address. Enter its password to join; your existing companies stay as they are.",
    },
    created: {
      lead: "There is no account at this address yet. Enter your name and a password and we will create it and add you to the company.",
      fullName: "Full name",
    },
    signedIn: {
      lead: "You are signed in as {email}. Confirm to join; your existing companies stay as they are.",
    },
    password: "Password",
    passwordHint: "At least 8 characters",
    join: "Join the company",
    joinCreate: "Create account and join",
    joining: "Joining…",
    wrongPassword: "Wrong password. You must use the account of the invited address.",
    failed: "Joining could not be completed.",
    switching: "Switching to your company…",
  },
  heldAnalysis: {
    title: "{n} analyses await your approval",
    titleFollowing: "{n} analyses with no question of their own",
    followingNote: "{n} more analyses carry no question of their own: they wait for the answer on their rows, or hold no rows. Not counted above.",
    hint: "These analyses finished but were not written to the company view: they wait for a person's decision. Until approved they are not used in the route, the radar or the reports.",
    approve: "Approve and finish",
    reject: "Reject",
    rejectReason: "Reason (optional)",
    viewResults: "Let me look at the results first",
    confirmTitle: "Approve this analysis?",
    confirmBody:
      "Once approved the analysis counts as complete: its results go into the company view and the other analyses start using this data. Who approved it is recorded.",
    confirmRejectTitle: "Reject this analysis?",
    confirmRejectBody:
      "A rejected analysis stays on record but does not enter the company view, the ledger or the radar. You can upload the file again. Who decided is recorded.",
    confirmApprove: "Yes, approve",
    confirmReject: "Yes, reject",
    cancel: "Cancel",
    approved: "Analysis approved.",
    rejected: "Analysis rejected.",
    actionFailed: "The decision was not saved. Make sure you may edit the books, and try again.",
    balanceProven: "This statement's running balances chain: if you approve it, the cash radar starts from its closing balance.",
    balanceFuture: "This statement is dated {date}, which is after today. Even if you approve it, the cash does not start from it: it is not today's cash and is counted once that day comes.",
    confirmBalanceNote: "The radar will start from the statement's closing balance. That is the bank's figure for the whole statement, so it also includes any rows still waiting for a decision.",
    confirmBalanceNoteRows: "The radar will start from the statement's closing balance. That is the bank's figure for the whole statement, so it also includes the {count} rows still waiting for a decision.",
    alreadyDecided: "This analysis was already decided, probably in another tab or by someone else. The list has been refreshed.",
    reasons: {
      rowsAll: "All {count} rows in the file wait for a person's decision. {summary}",
      rows: "{count} rows wait for a person's decision (not in the totals).",
      rowsResolved: "All {count} rows that were waiting in the file have been answered; no row waits for your review now.",
      confidence: "Confidence {pct}%; results under {threshold}% are used only with approval.",
      weakest: "Weakest link: {step} ({pct}%).",
      weakestNoPct: "Weakest link: {step}.",
      step: "The {step} step did not complete.",
      noRows: "No row could be read from this file, so there is nothing to approve.",
      unspecified: "No reason was recorded; you can look at the results and decide.",
    },
    steps: {
      data_ingestion: "File reading",
      pnl: "Income statement",
      cashflow: "Cash flow",
      forecast: "Forecast",
      anomaly: "Unusual-entry scan",
      multi_period: "Period comparison",
      tax: "Tax",
      budget: "Budget",
      reconciliation: "Figure cross-check",
      reflection: "Commentary quality",
      unknown: "analysis",
    },
    unreadable: {
      title: "This file could not be read",
      noDateAmount: "No date and amount columns were found in this file. Check the headers, or rename the columns and upload again.",
      noRows: "The file has a header row but no data rows under it.",
      noTransactions: "No transaction could be read from this file. Check that it is a bank statement or an invoice list.",
      generic: "This analysis could not be completed. Check the file and upload it again; if it keeps happening, write to us.",
      headersFound: "Headers found: {headers}",
      expected: "Expected kinds of column: {expected}",
      whatNext: "What to do: fix the headers in the file (date, amount, description) and upload it again.",
      noHeaders: "(no headers)",
    },
    queues: {
      title: "{n} decisions wait for you",
      none: "Nothing is waiting for your decision right now.",
      analyses: "Analyses",
      rows: "Rows to review",
      duplicates: "Possible duplicates",
      settlements: "Bank matches",
      plans: "Payment date proposals",
      agents: "Role results",
      rowsTitle: "{n} decisions about your records wait for you",
      rowsHint: "Rows that could not be read or are uncertain stay out of the totals; you decide each one.",
      openRows: "Open the rows",
      badge: "{n} decisions waiting",
      rowsCurrency: "Currency: affects {n} rows",
      rowsOther: "{n} more records also wait for you",
      rowsCurrencyHint: "Choose the company currency once; all of these rows follow that answer.",
    },
    setup: {
      waitingTitle: "Your statement is waiting for your approval",
      waitingBody: "The statement's running balances chain and nothing is missing from the file. Once you approve it, the radar starts from its closing balance.",
      waitingUnknownTitle: "An analysis is waiting for your approval",
      waitingUnknownBody: "Once approved, if it holds a proven bank balance the radar starts from it.",
      waitingCta: "Open approvals",
      running: "The analysis is running; the opening balance appears here when it ends.",
      analysesRunning: "{count} analyses running…",
      analysesHeld: "{count} analyses await your approval",
      analysesFollowing: "{count} analyses wait for the answer on their rows",
      analysesDone: "{count} analyses complete.",
    },
    pnl: {
      runningTitle: "The analysis is running",
      runningBody: "This page refreshes by itself when the results are ready.",
      heldTitle: "This analysis is waiting for your approval",
      heldBody: "The results are below, but they are not in the company view until you approve.",
      heldCta: "Open approvals",
      failedTitle: "This analysis did not complete",
      noReason: "No reason was recorded.",
    },
  },
  jobState: {
    failedBody: "Your file was received, but the analysis stopped before it produced results. You can try again with the same file or upload a different one.",
    retry: "Try again",
    retrying: "Starting…",
    retryFailed: "The analysis could not be restarted. {reason}",
    uploadOther: "Upload a different file",
    slowTitle: "This is taking longer than usual",
    slowBody: "Analyses usually finish within a few minutes; this one has been running for {minutes} minutes. You can keep this page open or come back later: the results appear here when they are ready.",
    slowHint: "If it is stuck, the system marks it as failed by itself and you can try again from here. Please do not upload the same file again meanwhile.",
  },
  globalError: {
    title: "Something went wrong",
    body: "The application could not be shown. Reload the page; if it keeps happening, write to us.",
    retry: "Try again",
    ref: "Reference: {digest}",
  },
  transactionsPage: {
    title: "Transactions",
    count: "{count} transactions",
    countFiltered: "{shown} of {total} transactions",
    partialList: "This analysis has {total} transactions; the list shows the newest {shown}. The totals above cover all of them; search, sorting and the CSV cover the listed rows only.",
    partialListOldTotals: "This analysis has {total} transactions; the list shows the newest {shown}. The totals above cover only the listed rows.",
    editHint: "click a category badge to correct it",
    totalIn: "Total In",
    totalOut: "Total Out",
    net: "Net",
    exportCsv: "Export CSV",
    exportAria: "Export transactions as CSV",
    searchPlaceholder: "Search description or vendor…",
    searchAria: "Search transactions",
    filterTypeAria: "Filter by type",
    allTypes: "All types",
    income: "Income",
    expense: "Expense",
    filterCategoryAria: "Filter by category",
    allCategories: "All categories",
    clear: "Clear",
    clearAria: "Clear filters",
    listAria: "Transaction list",
    colDate: "Date",
    colDescription: "Description",
    colVendor: "Vendor",
    colCategory: "Category",
    colAmount: "Amount",
    sortBy: "Sort by {label}",
    estimated: "estimated",
    estimatedTitle: "The source had no readable date. This is a placeholder; the entry is held for review.",
    kdvTitle: "KDV as the source document states it",
    stopajTitle: "Income-tax withholding as the source document states it",
    assumed: "{currency} assumed",
    assumedTitle: "The document did not state a currency; the organisation's base currency was assumed.",
    noMatch: "No transactions match the current filters.",
    showing: "Showing {from}–{to} of {total}",
    prev: "Previous page",
    next: "Next page",
    page: "Page {n}",
    emptyTitle: "No transactions yet",
    emptyBody: "Upload a financial document and run an analysis to see and edit transactions.",
    emptyCta: "Upload document",
    applyToVendor: "Apply to all from vendor",
  },
  decisionLog: {
    title: "Decision history",
    subtitle: "Every decision taken through Tiphys: who decided, what was shown at the time, what happened afterwards. The system proposes, a person decides; the record only puts dates side by side and never says why something happened.",
    empty: "No decision records match the current filters.",
    failed: "The decision history could not be read.",
    forbidden: "The decision history is open to the owner, admin, CFO, analyst and accountant roles.",
    loading: "Loading",
    filterKind: "Decision type",
    filterWho: "Who",
    filterFrom: "From",
    filterTo: "To",
    allKinds: "All types",
    everyone: "Everyone",
    clear: "Clear filters",
    colWhen: "When",
    colWho: "Decided by",
    colKind: "Type",
    colOutcome: "Outcome",
    viaHuman: "Person",
    viaRule: "Built-in rule",
    viaSystem: "System",
    ruleNote: "Rule {id}; a person may take it back.",
    unknownPerson: "Unknown member",
    unknownKind: "Other decision",
    unknownOutcome: "Recorded",
    historyTitle: "Decision history",
    historyEmpty: "No decision records for this item.",
    historyFailed: "The decision history could not be read.",
    historyForbidden: "You are not allowed to see these records.",
    historyOpen: "History of this item",
    historyShowing: "Showing the history of one item",
    showAll: "Show all",
    detail: "Basis",
    before: "Before",
    after: "After",
    evidence: "Linked records",
    reason: "Reason",
    replaces: "Took back or replaced this decision",
    replacedBy: "Replaced later",
    prev: "Previous page",
    next: "Next page",
    page: "Page {n}",
    kinds: {
      category_correction: "Category correction",
      duplicate_resolution: "Possible duplicate",
      settlement_match: "Bank match",
      held_run_release: "Held run decision",
      held_row_resolution: "Held row answer",
      balance_reverification: "Balance re-verification",
      earlier_reading: "Record from an earlier reading",
      account_identity: "Account identity",
      own_transfer: "Own-account transfer",
      base_currency_confirmation: "Company currency",
      file_direction_answer: "File direction answer",
      direction_mapping: "Direction mapping",
      plan_change: "Payment plan change",
      briefing_release: "Briefing release",
      month_close: "Month close",
      smmm_onay: "Accountant approval",
      erasure: "Erasure",
      automation_rule_change: "Automatic rule (related party, trigger, learned rule)",
      counterparty_alias: "Counterparty alias",
      customer_link: "Combining customer names",
      owner_statement: "Owner statement",
      size_profile: "Company size",
      authority_policy_change: "Authority policy",
      member_change: "Membership change",
      action_decision: "Action decision",
      packet_finalization: "Packet seal",
      agent_conflict_resolution: "Agent conflict resolution",
      company_view_adoption: "Company view adopted",
      security_setting_change: "Security setting (IP allow-list)",
      context_reset: "Company context reset",
      compliance_filing: "Compliance filing (breach, SOX)",
      column_mapping_acceptance: "Column mapping accepted",
      org_identity_change: "Company identity (tax no., country, packs)",
      materiality: "Materiality threshold",
      briefing_recipients: "Briefing to the accountant",
      data_export: "Company data export",
      summary_prepared: "Weekly summary prepared",
      retention_policy_change: "Retention periods",
      llm_data_mode_change: "Data sent to the AI provider",
    },
    outcomes: {
      confirmed: "Confirmed",
      rejected: "Rejected",
      undone: "Undone",
      approved: "Approved",
      withdrawn: "Withdrawn",
      proposed: "Proposed",
      enabled: "Enabled",
      disabled: "Disabled",
      revoked: "Revoked",
      created_disabled: "Created disabled",
      changed: "Changed",
      reset: "Reset",
      accepted: "Accepted",
      certified: "Certified",
      breach_recorded: "Breach recorded",
      marked_notified: "Marked as notified",
      kept_separate: "Kept separate",
      same_document: "Same document",
      linked: "Marked as the same customer",
      unlinked: "Combination taken back",
      corrected: "Corrected",
      sent: "Sent",
      requested: "Requested",
      prepared: "Prepared",
      scheduled: "Scheduled",
      cancelled: "Cancelled",
      executed: "Done",
      erasure_scheduled: "Erasure scheduled",
      erasure_cancelled: "Erasure cancelled",
      member_erased: "Member data erased",
      approved_not_executed: "Approved, not executed",
      applied: "Applied",
      activated: "Activated",
      smmm_added: "Accountant added",
      smmm_removed: "Accountant removed",
      removed: "Removed from the company",
      invited: "Invited",
      joined: "Joined",
      invite_cancelled: "Invitation cancelled",
      answers_recorded: "Answers recorded",
      profile_confirmed: "Profile confirmed",
      created: "Created",
      held: "Held",
      overridden: "Overridden",
      remembered: "Remembered",
      updated: "Updated",
      proposal_acknowledged: "Proposal acknowledged",
      owner_override: "Owner's decision",
      finalized: "Sealed",
      closed: "Closed",
      entered: "Recorded",
      chased: "Called",
      chase_withdrawn: "Call mark withdrawn",
      reminder_prepared: "Reminder draft prepared",
      reported_done: "Reported as done",
      deferred: "Deferred",
      dismissed: "Dismissed",
      same: "Same account",
      different: "Different accounts",
      only_income: "All income",
      only_expense: "All expense",
      mixed: "Mixed",
      as_read: "As read",
      balance: "By the balance",
      inverted: "Inverted",
      sign_correct: "Sign is correct",
      sign_inverted: "Sign is inverted",
      verified: "Verified",
      unverified: "Could not be verified",
      set_aside: "Taken out of the totals",
      restored: "Counted in the totals again",
      weak: "Verified on assumption only",
      accept_a: "View A accepted",
      accept_b: "View B accepted",
      custom: "Custom decision",
    },
    history: {
      digestTitle: "This month's decisions",
      digestTotal: "{n} decision records",
      digestKnown: "{n} of them have a fact recorded afterwards",
      digestByKind: "By kind",
      digestAmounts: "Amounts the decisions were about (each item once; currency and direction kept apart)",
      digestNoAmounts: "No decision this month is tied to a receivable or payable item.",
      digestEmpty: "No decision records this month.",
      digestTruncated: "The month holds many records; only the newest {n} were counted.",
      notAMeasure: "These numbers are not a measure of success.",
      directionReceivable: "receivable",
      directionPayable: "payable",
      monthLabel: "Month",
      search: "Search customer / supplier",
      searchPlaceholder: "Type a name",
      filterCurrency: "Currency",
      allCurrencies: "All",
      filterState: "Result",
      stateAny: "All",
      stateKnown: "Result known",
      stateUndetermined: "Not yet known",
      exportLabel: "Export",
      exportFailed: "The file could not be prepared.",
      colSubject: "Subject",
      colDecision: "Decision",
      colShown: "Shown at the time",
      colQuestion: "Question",
      undo: "Take the answer back",
      undoHint: "If you take it back the question opens again and the figures return to what they were before the answer.",
      undoFailed: "The answer could not be taken back.",
      colAnswer: "Answer chosen",
      colLater: "What happened after",
      shownNone: "no record",
      changeRecorded: "Recorded",
      changeWas: "Before",
      subjectNone: "No subject recorded",
      amountNone: "no amount recorded",
      badgeKnown: "A later fact is recorded",
      badgeUndetermined: "Not yet known",
      badgeNotTracked: "Nothing is followed for this kind",
      open: "Details",
      drawerTitle: "Decision details",
      drawerFailed: "The decision details could not be read.",
      drawerLoading: "Loading details",
      changeLabel: "Before → after",
      chainTitle: "This decision's chain",
      chainCurrent: "This decision",
      laterTitle: "What happened after",
      laterNote: "Facts recorded from the day of the decision on, with their dates. It does not say why anything happened.",
      laterNone: "Not yet known: no later fact is recorded.",
      laterNotTracked: "Later facts are not followed for this kind of decision.",
      promisedOn: "promised day: {date}",
      newDate: "date: {date}",
      laterCount: "{n} facts",
      truncated: "The search is limited to the newest {n} decisions; narrow the filters.",
      emptyAll: "No decision records yet. A decision shows up here once it is made.",
      weekOf: "week of {date}",
      who: "Decided by",
    },
    facts: {
      payment_matched: "Bank movement matched",
      plan_change_requested: "Payment date change requested",
      plan_change_approved: "Payment date change approved",
      plan_change_rejected: "Payment date change rejected",
      plan_change_withdrawn: "Payment date change withdrawn",
      chase_marked: "Reminder marked as done",
      chase_withdrawn: "Reminder mark taken back",
      entry_cancelled: "Cheque/note entry cancelled",
    },
  },
  decisionOutcome: {
    title: "Weekly decisions and their results",
    subtitle: "The step proposed in the Monday briefing, your answer, and what was matched in the bank records afterwards. The record shows matched payments only; it does not say why a result came about.",
    loading: "Loading",
    empty: "No answered weekly decisions yet",
    failed: "The results of the weekly decisions could not be read.",
    retry: "Try again",
    more: "Show more",
    proposed: "Proposed",
    recordedOn: "Recorded: {date}",
    weekOf: "Week of {date}",
    shownText: "What you were shown",
    statementLabel: "Owner's statement",
    statementLine: "{answer} · {date}",
    statementNote: "Note: {note}",
    expectedActual: "Expected / Actual",
    responses: { done: "Done", deferred: "Postpone", dismissed: "Not needed" },
    line: {
      confirmed: "Expected {expected} · Actual {matched} — matched with a bank record dated {date}",
      confirmedNoDate: "Expected {expected} · Actual {matched} — matched with a bank record",
      partial: "Expected {expected} · Actual {matched} / {expected}",
      partialOn: "Expected {expected} · Actual {matched} / {expected} — latest match {date}",
      notYet: "Expected {expected} · No matching payment yet",
      unknownCurrency: "Expected {expected} · Actual —",
    },
    overdue: " · {n} days past its due date",
    beforeResponse: "The payment had arrived before your answer",
    unknown: {
      noItems: "Unknown: this decision record has no invoice information",
      itemsMissing: "Unknown: none of the recorded invoices exist any more",
      generic: "Unknown",
    },
    missingItems: "{n} of the recorded invoices no longer exist; the lines above cover the rest.",
    deferral: {
      paidOnOrAfter: "Paid on or after the new date ({paid}; new date {new})",
      paidBefore: "Paid before the new date ({paid}; new date {new})",
      notYet: "Not paid yet (new date {new})",
      unknown: "No new date recorded",
      originalDue: "Previous due date: {date}",
    },
  },
  codes: {
    unknown: "Unknown status: {code}",
    category: {
      revenue: "Revenue",
      cogs: "Cost of goods sold",
      salary: "Salary",
      rent: "Rent",
      utilities: "Utilities",
      marketing: "Marketing",
      technology: "Technology",
      tax: "Tax",
      loan: "Loan",
      other_expense: "Other expense",
      other_income: "Other income",
      tax_payment: "Tax / social security payment",
      transfer: "Transfer",
    },
    role: {
      owner: "Owner",
      admin: "Admin",
      cfo: "CFO",
      analyst: "Analyst",
      viewer: "Viewer",
      smmm: "SMMM (certified public accountant)",
    },
    jobStatus: {
      pending: "Queued",
      ingesting: "Reading document",
      analyzing: "Analysing",
      awaiting_review: "Awaiting approval",
      completed: "Completed",
      failed: "Failed",
      running: "Running",
      queued: "Queued",
    },
    health: {
      excellent: "Excellent",
      good: "Good",
      warning: "Warning",
      critical: "Critical",
    },
    severity: {
      critical: "Critical",
      high: "High",
      medium: "Medium",
      low: "Low",
      warning: "Warning",
      info: "Info",
    },
    integrationStatus: {
      pending: "Setup pending",
      active: "Connected",
      error: "Error",
      disconnected: "Disconnected",
      expired: "Expired",
      firma_secimi: "Waiting for company selection",
    },
    syncStatus: {
      success: "Succeeded",
      error: "Error",
      partial: "Partially completed",
      running: "Running",
    },
    conflictStatus: {
      open: "Open",
      resolved: "Resolved",
      dismissed: "Dismissed",
      escalated: "Escalated",
    },
    resolution: {
      pending: "Pending",
      open: "Open",
      approved: "Approved",
      rejected: "Rejected",
      resolved: "Resolved",
      dismissed: "Dismissed",
      acknowledged: "Acknowledged",
    },
  },
  categoryEditor: {
    listLabel: "Select category",
    triggerLabel: "Category: {category}. Click to change.",
    updated: "Category updated",
    updateFailed: "Failed to update category",
    savedAsRule: "Saved as rule for future transactions",
  },
  scanToast: {
    complete: "Scan complete: {n} anomalies found",
    critical: "{n} critical issues need attention",
    failed: "Scan failed",
    dismiss: "Dismiss notification",
  },
  entry: {
    sessionExpired: "Your session has expired. Sign in again to continue; you will return to the same page. Anything not yet saved (a file you chose, a form you filled in) has to be entered again.",
    loading: "Loading…",
    continue: "Continue",
  },
  ccLeftovers: {
    crossTitle: "Signals read together",
    crossCount: "{n} links found",
    crossEmptyTitle: "No signals affecting each other right now.",
    crossEmptyBody: "As more analyses finish, the links between finance and other areas are listed here.",
    metrics: {
      "finance.runway_months": "Cash runway",
      "finance.revenue": "Revenue",
      "finance.gross_margin": "Gross margin",
      "finance.net_margin": "Net margin",
      "finance.ebitda": "EBITDA",
      "finance.operating_cashflow": "Operating cash flow",
      "finance.critical_anomalies": "Critical anomalies",
      "growth.blended_cac": "Customer acquisition cost",
      "growth.conversions": "Customers won",
      "growth.overall_roas": "Return on ad spend",
      "ops.bottleneck_count": "Blocked processes",
      "ops.sla_breach_rate": "Service-level breach rate",
      "people.attrition_rate": "Staff attrition rate",
      "people.headcount": "Headcount",
      "people.turnover_rate": "Staff turnover rate",
      "risk.critical_kri_count": "Critical risk indicators",
      "risk.overall_score": "Overall risk score",
      "tech.debt_score": "Technical debt score",
      "tech.health_score": "Technology health score",
      "tech.infra_waste_pct": "Infrastructure waste",
      "tech.velocity_trend": "Delivery speed trend",
    },
  },
  ccPage: {
    companyHealth: "Company health",
    nineAgentAvg: "9-agent average",
    semanticBrief: "Semantic decision brief",
    owner: "Owner: {owner}",
    managementLayer: "Management Layer v1.5",
    checking: "checking",
    escalationActive: "Escalation active",
    slaBreachDetected: "{n} SLA breach detected",
    recentFailuresReview: "Recent failures require operator review",
    openConflicts: "{n} open agent conflicts",
    generateDeck: "Generate board deck",
    completedJobs: "Completed jobs",
    failedJobs: "Failed jobs",
    awaitingReview: "Awaiting review",
    queueDepth: "Queue depth",
    notAvailable: "n/a",
    slaP95: "SLA (P95)",
    completion: "completion",
    firstResult: "first result",
    slaBreaches: "SLA breaches",
    noSlaBreaches: "No active SLA breaches.",
    breachLine: "{status} for {age} min (threshold {threshold} min)",
    recentFailures: "Recent failures",
    noRecentFailures: "No failed jobs in recent window.",
    unknownError: "Unknown error",
    suggestedActions: "Suggested actions",
    autoChain: "Auto-chain pipeline",
    cfoAutoChain: "CFO auto-chain",
    agentsCompletedAria: "{done} of {total} agents completed",
    loadingAria: "Loading Command Center",
    analysisFailed: "Analysis failed",
    loadFailedBody: "Command Center could not be loaded right now. Try again in a moment.",
    retry: "Retry",
    heading: "Executive Command Center",
    agentsCount: "{n} agents",
    liveSync: "live sync",
    refreshAria: "Refresh Command Center",
    refreshing: "Refreshing…",
    refresh: "Refresh",
    noDataTitle: "No data yet",
    noDataBody: "No data yet — upload a file first.",
    noDataUpload: "Upload a file",
    noDataGuide: "See the first steps",
    agentsNeedAttention: "{n} agent(s) require immediate attention",
    highRisks: "{n} high-severity cross-domain risk(s)",
    agentHealthStatus: "Agent health status",
    hideDetails: "Hide details",
    showAgentHealth: "Show agent health",
    agentsTracked: "{n} agents tracked · expand for per-agent health scores",
    crossDomainRisks: "Cross-domain risks",
    quickWins: "Quick wins — actionable now",
    lastUpdated: "Last updated: {when}",
    footerHint: "This dashboard synthesises data from all executive agents. Refresh to run a new analysis.",
    ceoSynthesisNode: "CEO synthesis",
  },
  codesAgent: {
    CFO: "CFO",
    CEO: "CEO",
    CTO: "CTO",
    CMO: "CMO",
    COO: "COO",
    CHRO: "HR (CHRO)",
    Compliance: "Compliance",
    Risk: "Risk",
    "Internal Audit": "Internal audit",
    Audit: "Audit",
  },
  shell: {
    userMenu: "User menu",
    workspaceSettings: "Company settings",
    billing: "Billing",
    signOut: "Sign out",
    criticalAnomalies: "{n} critical anomalies",
    homeAria: "{name} — home",
    mainNav: "Main navigation",
    recentAnalyses: "Recent analyses",
    unreadableTag: "could not be read",
    upgradePlan: "Upgrade plan",
    upgradeHint: "All management views",
    planChip: "Plan: {plan}",
    breadcrumb: "Breadcrumb",
    sidebarNav: "Sidebar navigation",
    mobileNav: "Mobile navigation",
    closeMenu: "Close menu",
    openMenu: "Open menu",
    printedOn: "Printed on {date}",
  },
  feedback: {
    open: "Feedback",
    title: "Leave feedback",
    subtitle: "Tell us what is missing and what works; it takes a minute.",
    close: "Close",
    ratingAnalysis: "Overall analysis",
    ratingAccuracy: "Accuracy",
    ratingUsefulness: "Usefulness",
    ratingSpeed: "Speed",
    starAria: "{label}: {n} out of 5 stars",
    npsQuestion: "How likely are you to recommend this product to a colleague?",
    npsAria: "Recommendation score: {n}",
    npsLow: "Not at all likely",
    npsHigh: "Extremely likely",
    commentPlaceholder: "How did this page help you? (optional)",
    gapPlaceholder: "Is anything missing? (optional)",
    needInput: "To send, give a rating or write a few words.",
    submit: "Send",
    sending: "Sending…",
    later: "Not now",
    successTitle: "Thank you, your note reached us.",
    successBody: "Your feedback is saved. You can leave another note if you like.",
    errorGeneric: "Your note could not be sent. What you wrote is kept; try again in a moment.",
    errorSession: "Your session seems to have expired. What you wrote is kept; sign in again and retry.",
    errorInvalid: "Your note was not accepted. Shorten the text and try again.",
    errorSummary: "Page error report. Page: {path}. Error type: {name}. Reference: {digest}.",
    errorReport: "Report the problem",
    errorReportHint: "Your feedback is saved together with your account. An error report automatically adds only the error name, reference code and page address.",
  },
  billingSuccess: {
    titlePaid: "Your plan: {plan}",
    bodyPaid: "Your company's recorded plan is {plan}. This is read from the subscription record.",
    titleNone: "No completed payment on record",
    bodyNone: "Your company is on the {plan} plan; there is no completed payment on record for it. If online payment is not open, write to us to change plans.",
    titleUnknown: "Subscription status could not be read",
    bodyUnknown: "Your company's plan could not be read right now. This page does not mean a payment went through; see the Billing page for the status.",
    back: "Back to billing",
    open: "Home",
    popular: "Popular",
  },
  conflicts: {
    title: "Figures that do not match",
    openCount: "{n} open",
    run: "Compare {topic}",
    loading: "Loading…",
    unavailable: "This section could not be loaded right now.",
    none: "No figures disagree with each other.",
    versus: "and",
    resolve: "Resolve",
    reconcile: "Reconcile {a} vs {b} on {topic}",
    ledgerSource: "Ledger",
    topics: {
      revenue_vs_canonical_inflow: "Revenue vs money actually received",
      growth_vs_cash: "Growth spend vs cash runway",
      cash_risk: "Cash risk",
      revenue_outlook: "Revenue outlook",
    },
  },
  boardDeck: {
    title: "Board deck viewer",
    slide: "Slide",
    previous: "Previous slide",
    next: "Next slide",
    navigation: "Slide navigation",
    goTo: "Go to slide {n}",
  },
  pipelineGraph: {
    close: "Close",
    group: "Group",
    status: "Status",
    confidence: "Confidence",
    duration: "Duration",
    graphAria: "Agent pipeline graph",
    statuses: {
      pending: "Pending",
      running: "Running",
      success: "Completed",
      error: "Error",
      completed: "Completed",
      failed: "Failed",
    },
  },
  evidenceUi: {
    noEvidence: "no evidence · unverified",
    tx: "tx ×{n}",
    semantic: "semantic ×{n}",
    disclaimer: "disclaimer applied",
    metricsTitle: "Company indicators",
    metricOther: "Other indicator",
    yes: "Yes",
    no: "No",
    metricNames: {
      "finance.runway_months": "Cash runway",
      "finance.revenue": "Revenue",
      "finance.operating_cashflow": "Operating cash flow",
      "finance.net_margin": "Net margin",
      "finance.gross_margin": "Gross margin",
      "finance.ebitda": "EBITDA",
      "finance.critical_anomalies": "Critical anomalies",
      "finance.canonical_inflow": "Recorded inflow",
      "finance.canonical_outflow": "Recorded outflow",
      "finance.canonical_quality_score": "Data quality score",
      "growth.overall_roas": "Return on ad spend",
      "growth.blended_cac": "Customer acquisition cost",
      "risk.overall_score": "Risk score",
      "people.headcount": "Headcount",
      "people.attrition_rate": "Attrition rate",
    },
    period: "Period · {period}",
    decisionBrief: "Decision brief →",
    baselinePrefix: "baseline · {label}",
    baselineTitle: "Simulation baseline: {label}",
    baselineSources: {
      semantic: "Semantic snapshot",
      context: "Agent context",
      job: "Analysis job",
      none: "No baseline",
    },
  },
  systemStatus: {
    online: "Online",
    offline: "Offline",
    checking: "Checking…",
    active: "{n} active",
    title: "System status",
    apiDocs: "API docs",
    apiDocsAria: "Open API documentation",
    backend: "Backend API",
    activeAnalyses: "Active analyses",
    completedToday: "Completed today",
    refreshNote: "Refreshes every 30 seconds",
  },
  sweepMisc: {
    trendingUp: "Trending up",
    trendingDown: "Trending down",
    stable: "Stable",
    busFactor: "bus factor",
    median: "Median",
    aiChat: "AI chat",
    aiPipeline: "AI agent pipeline",
    companyPlaceholder: "Acme Corp",
  },
  passwordReset: {
    forgot: {
      title: "Reset your password",
      lead: "Enter the e-mail address of your account. If it can be reset here, we send a link that works for 30 minutes.",
      email: "E-mail",
      submit: "Send reset link",
      submitting: "Sending…",
      sentTitle: "Check your e-mail",
      sentBody: "If an account at this address can be reset, a link is on its way. It works once and expires in 30 minutes. Accounts that sign in with Google or Microsoft keep using that sign-in.",
      tooMany: "Too many attempts. Wait a little and try again.",
      failed: "The request could not be sent. Try again.",
      back: "Back to sign in",
    },
    reset: {
      title: "Choose a new password",
      lead: "Signing in again will be needed everywhere after this.",
      newPassword: "New password",
      passwordHint: "At least 8 characters",
      confirm: "Repeat the new password",
      mismatch: "The two passwords differ.",
      submit: "Set new password",
      submitting: "Saving…",
      successTitle: "Your password is changed",
      successBody: "All your earlier sessions have ended. Sign in with the new password.",
      signIn: "Sign in",
      invalidTitle: "This reset link is not valid",
      invalidBody: "The link is incomplete or wrong. Request a new one.",
      expiredTitle: "This reset link has expired",
      expiredBody: "Reset links last 30 minutes. Request a new one.",
      usedTitle: "This reset link was already used",
      usedBody: "A link works once. If it was not you, request a new link and change your password again.",
      requestNew: "Request a new link",
      tooMany: "Too many attempts. Wait a little and try again.",
      failed: "The password could not be changed. Try again.",
    },
  },
  firstRun: {
    registerSteps: {
      termsNotPublished: "The terms of use and the privacy notice have not been published yet; you will be asked to accept them once they are.",
      account: "Account",
      company: "Company",
      companyTitle: "Create your company",
      companyNameLabel: "Company name",
      fullNamePlaceholder: "Your first and last name",
      companyNamePlaceholder: "Your company's name",
      companyHint: "Your team will work under this company.",
      createCompany: "Create company",
    },
    registerErrors: {
      emailInvalid: "The e-mail address does not look valid. Example: name@company.com",
      emailTaken: "An account with this e-mail address already exists. Sign in or reset your password.",
      passwordShort: "The password must be at least 8 characters.",
      passwordRejected: "This password was not accepted. Try a longer or less guessable one.",
      nameInvalid: "The name is not valid. Enter your first and last name.",
      general: "Sign-up did not complete. Check the details and try again.",
      unreachable: "The server could not be reached. Check your connection and try again.",
      fixBelow: "Nothing was created. Fix the field below; what you typed is kept, only retype the password.",
    },
    companyName: {
      carried: "The name you entered at sign-up is here; change it if you like.",
    },
    currency: {
      title: "Your company's currency",
      body: "You choose the currency; Tiphys does not guess. It is used to read rows that name no currency and to label the totals. Your choice is written to the decision record.",
      label: "Currency",
      placeholder: "Choose a currency",
      confirm: "Confirm the currency",
      saving: "Saving…",
      confirmed: "The company currency was confirmed as {code}.",
      failed: "The currency could not be saved. Try again.",
      ownerOnly: "Only the company's owner or an admin can confirm the company currency.",
    },
    uploadAllowance: {
      left: "{used} of this month's {limit} uploads used; {left} left.",
      none: "All {limit} uploads this month are used; no new file can be added.",
      renews: "Renews on {date}.",
      askInviter: "To change your plan, contact the person who invited you.",
      askContact: "For more uploads write to us: {contact}",
      noneShort: "This month's upload allowance is used up; no file was added.",
      unreadable: "This month's file allowance could not be read just now; you can still try the upload.",
    },
    emptyPages: {
      openLatest: "Opening the latest analysis…",
      noResultTitle: "This analysis has nothing to show here",
      noResultBody: "Your file was read and the analysis finished, but it produced nothing for this page. You do not need to upload the file again; you can see your cash position on the Cash radar.",
      noResultCta: "Go to the Cash radar",
    },
  },
  emailVerification: {
    title: "Verify your e-mail",
    verifying: "Verifying your address…",
    successTitle: "Your address is verified",
    successBody: "Your account is active. Sign in to continue.",
    signIn: "Sign in",
    invalidTitle: "This verification link is not valid",
    invalidBody: "The link is incomplete or wrong. Request a new one.",
    expiredTitle: "This verification link has expired",
    expiredBody: "Verification links last 48 hours. Request a new one.",
    usedTitle: "This verification link was already used",
    usedBody: "If your address is verified you can sign in.",
    failedTitle: "The address could not be verified",
    failed: "Something went wrong. Try again in a moment.",
    resendLead: "Enter the address you registered with and we send the verification link again.",
    email: "E-mail",
    resend: "Send the link again",
    sending: "Sending…",
    sentTitle: "Check your e-mail",
    sentBody: "If this address has an account that is waiting to be verified, a new link is on its way.",
    tooMany: "Too many attempts. Wait a little and try again.",
    notSent: {
      title: "E-mail not sent",
      body: "Your account was created but the verification e-mail could not be sent; the link will not reach you. To sign in, contact the person who invited you.",
      recorded: "No e-mail is sent in this environment; the verification link was only recorded. Your account stays inactive until the link is opened.",
      noLink: "E-mail cannot be sent right now; no link will reach you. To get into your account, contact the person who invited you.",
    },
    registered: {
      title: "Check your e-mail",
      body: "We sent an e-mail to this address. If you just opened an account, open the link in it, then sign in; you cannot sign in before that. If an account already exists at this address, the e-mail holds the sign-in and password-reset links.",
      resend: "Did not get it? Send the link again",
    },
    unverified: {
      body: "Your e-mail address is not verified yet. Open the link we sent you, or ask for a new one.",
      resend: "Send the verification link again",
    },
  },
  ipAllowList: {
    title: "IP allow-list",
    intro: "While it is on, the company can only be entered from the listed addresses; requests from any other address are refused. Only the company owner changes the list.",
    readOnly: "Only the company owner can change this list. You can view it here.",
    loading: "Loading",
    loadFailed: "The IP allow-list could not be read.",
    forbidden: "Only the company's owner and admins can see the IP allow-list.",
    stateOn: "Status: on. Only the listed addresses can get in.",
    stateOff: "Status: off. Any address can get in.",
    callerIp: "The address the server sees for you: {ip}",
    callerUnknown: "The address the server sees for you could not be read.",
    listTitle: "Listed addresses",
    listEmpty: "No addresses on the list.",
    unsaved: "There are unsaved changes.",
    toggleLabel: "Turn the IP allow-list on",
    addLabel: "Address or network (CIDR)",
    addPlaceholder: "203.0.113.5 or 10.0.0.0/8",
    add: "Add to list",
    addMine: "Add my address ({ip})",
    remove: "Remove",
    removeLabel: "Remove {cidr} from the list",
    needEntry: "A list that is on needs at least one address.",
    save: "Save",
    saving: "Saving",
    saved: "Saved. The change was written to the decision record.",
    saveFailed: "Not saved: the server could not be reached.",
    revert: "Undo changes",
    refusedTitle: "The server refused the change",
    errors: {
      invalid: "Not a valid CIDR: '{value}'",
      catchAll: "0.0.0.0/0 and ::/0 allow everyone; turn the list off instead.",
      mapped: "Write an IPv4 address as IPv4 (the ::ffff: form is not accepted).",
      duplicate: "This address is already on the list: {value}",
      tooMany: "At most {max} addresses or networks.",
    },
    lockout: {
      title: "Not saved: access could be cut off",
      intro: "What the server says:",
      hint: "If you save anyway, this is what happens. If you cancel, nothing changes.",
      confirm: "I understand, save anyway",
      cancel: "Cancel",
    },
  },
  deliveryStatus: {
    title: "Last status of notification destinations",
    intro: "What last happened to your Slack and webhook destinations. The full address is never shown, only the host name.",
    loading: "Loading",
    loadFailed: "The delivery status could not be read.",
    forbidden: "Only the company's owner and admins can see the delivery status.",
    empty: "No delivery to a notification destination has been tried yet.",
    channels: { slack: "Slack", webhook: "Webhook destination" },
    failing: "Failing now",
    working: "Last attempt succeeded",
    lastSuccess: "Last successful delivery: {when}",
    noSuccess: "No successful delivery",
    lastFailure: "Last failed delivery: {when}",
    noFailure: "No failed delivery",
    reason: "Reason: {reason}",
    reasonFallback: "no reason given",
  },
  failedEmails: {
    title: "E-mails that could not be sent",
    intro: "E-mails that could not be delivered. You can send a failed one again once the cause is fixed; the system retries the others by itself.",
    loading: "Loading",
    loadFailed: "The failed e-mails could not be read.",
    forbidden: "Only the company's owner and admins can see failed e-mails.",
    empty: "No failed e-mails.",
    failed: "Could not be sent, given up",
    retrying: "The system will try again",
    retryingAt: "The system will try again: {when}",
    attempts: "{n} attempts",
    reason: "Reason: {reason}",
    reasonFallback: "no reason given",
    retry: "Send again",
    queued: "Queued again. It will be tried again within a few minutes.",
    retryFailed: "The e-mail could not be queued again. Try again in a moment.",
  },
  liveRefusal: {
    title: "The live connection was closed",
    generic: "The server closed this connection as not allowed: the company's IP allow-list or your membership may be the cause.",
    recovery: "The company owner can change the list from an allowed address. If the owner is locked out too, ask your platform administrator to remove the list. If your membership was removed, contact the company's admin.",
  },
  notFound: {
    title: "This page is not available",
    body: "The address is wrong, or this screen is not part of your company.",
    home: "Back to the app",
  },
  noticeGate: {
    title: "Please read before you continue",
    intro: "The current version of the privacy notice and the terms of use has not been accepted on your account yet. The version you accept and the date are recorded.",
    version: "Version {v}",
    open: "Open the full text (new tab)",
    notPublished: "{doc} has not been published yet; you will be asked to accept it once it is.",
    consequence: "If you do not accept, the app stays closed to you. You can sign out at any time.",
    accept: "I have read it, I accept",
    accepting: "Saving…",
    signOut: "Sign out",
    acceptFailed: "Your acceptance could not be saved. Try again in a moment.",
    stale: "The text was updated while this page was open. The new version is shown now; please read it again.",
    loading: "Loading…",
    loadFailed: "Your notice status could not be loaded just now.",
    retry: "Try again",
    blockedTitle: "The app cannot open on this installation yet",
    blockedIntro: "The privacy notice and the terms of use have not been published on this installation yet.",
    blocked: "Accepting a text nobody can read proves nothing, so accepting is closed and the app stays closed on this installation until the text is published.",
    blockedNext: "There is nothing for you to do: once the text is published you will be asked to accept it at your next sign-in and the app will open. Ask whoever operates this installation when that will be.",
  },
  aiOff: {
    title: "Switched off in this environment",
    body: "The AI features are not enabled here, and no company data is sent to any AI service. The weekly screens do not depend on them.",
  },
  settingsPrivacy: {
    title: "Data and privacy",
    subtitle: "See which personal data is kept, who receives it, how long it is kept and how to have it erased.",
    loading: "Loading…",
    loadFailed: "This section could not be loaded just now. Try again in a moment.",
    notices: {
      title: "Privacy notice and terms of use",
      intro: "The texts are the documents our company publishes; here we record which version you accepted.",
      privacyNotice: "Privacy notice",
      terms: "Terms of use",
      version: "Version {v}",
      acceptedOn: "You accepted it on {date}",
      mustAccept: "You need to accept the new version.",
      accept: "I have read it and accept",
      saving: "Saving…",
      noLink: "{doc} has not been published yet; you will be asked to accept it once it is.",
      openText: "Open the text",
    },
    mine: {
      title: "My data",
      intro: "Download the personal data this product holds about you (profile, memberships, your own activity records) as a machine-readable file.",
      download: "Download my data",
      downloading: "Preparing…",
      downloadFailed: "The file could not be downloaded. Try again in a moment.",
      deleteTitle: "Delete my account and personal data",
      deleteIntro: "After {days} days your account is closed; your name, e-mail address, password and sessions are erased. The company's records and decisions stay, under a pseudonym that does not show who you were. This cannot be undone; you can cancel while you wait.",
      emailLabel: "Type your e-mail address to confirm",
      deleteButton: "Delete my account",
      working: "Saving…",
      scheduled: "Deletion scheduled: it will happen on {date}. You can cancel until then.",
      soleOwner: "You are the only owner of this company, so the account is not deleted on its own. First ask for the company's data to be erased below. When the company is erased, accounts that belong only to it are erased with it; you do not need to delete the account separately.",
      wrongEmail: "The address you typed must be the one on your account.",
      failed: "The request could not be made. Try again in a moment.",
    },
    company: {
      title: "Company data",
      ownerOnly: "Only the owner of the company can do these.",
      exportTitle: "Export the company's data",
      exportIntro: "The ledger, open items, journal, decisions, settings, members and uploaded files are prepared in one ZIP file as documented JSON. Passwords, keys and tokens are never put in the bundle. The download link is valid for a limited time.",
      exportRequest: "Prepare the export",
      exportWorking: "Preparing. You can close this page; it will show here when it is ready.",
      exportReady: "Ready. It can be downloaded until {date}.",
      exportDownload: "Download the ZIP file",
      csvIntro: "If you only want tables (Excel-compatible, UTF-8):",
      csvLedger: "Ledger rows (CSV)",
      csvOpenItems: "Open items (CSV)",
      exportFailed: "The export could not be prepared. You can ask for it again.",
      exportFailedRequest: "The export could not be requested. Try again in a moment.",
      eraseTitle: "Ask for the company's data to be erased",
      eraseIntro: "{days} days after you confirm, the company's personal data is erased; accounting records are kept for the statutory period but their personal fields are cleared; uploaded files are deleted. This cannot be undone; you can cancel while you wait.",
      eraseRequest: "Create an erasure request",
      erasePhrase: "To confirm, type the company name exactly: {phrase}",
      eraseConfirm: "Confirm the erasure",
      eraseScheduled: "Erasure scheduled: it will happen on {date}.",
      eraseCancel: "Cancel the request",
      eraseFailed: "The action could not be completed. Try again in a moment.",
      pendingTitle: "Pending erasure requests",
      kindOrg: "Company data",
      kindMember: "Member account",
      states: {
        pending: "The request is open and waiting for your confirmation. It expires if it is not confirmed.",
        scheduled: "Scheduled: the erasure will run on {date}. You can cancel until then.",
        executing: "The erasure is running now. It can no longer be cancelled.",
        cleanupPending: "The records have been erased; files and caches are still being cleared. It cannot be cancelled and finishes on its own.",
        failed: "The erasure did not complete this time. The system retries automatically. If it goes on, contact support.",
        blocked: "The erasure could not be run and was stopped. Contact support.",
        contactWith: "Support: {contact}",
        contactNone: "No support address is set up; ask your platform administrator.",
        reference: "Reference: {id}",
      },
    },
    thirdParties: {
      title: "Third parties the data goes to",
      intro: "The services below can receive personal data when the feature is on. Where data is not masked before it is sent, that is said plainly.",
      masked: "Masked before it is sent",
      notMasked: "Not masked before it is sent",
      maskedPartly: "Identifiers and the names we hold are replaced before sending; free text can remain (see the section below)",
      aiOff: "AI is off in this environment; your company data is not sent to any model.",
      aiOn: "AI is on in this environment. Mode: {mode}. Provider: {provider}.",
      aiOnNoProvider: "AI is on in this environment. Mode: {mode}. No provider address is configured.",
      aiStatusLoading: "Could not read whether AI is on in this environment.",
      reaches: "It can come from these records",
      items: {
        llm_provider: {
          name: "AI provider",
          sends: "Only when AI is on in this environment, and in the mode the company chose. Figures, dates and currencies go as they are in the books; counterparty, vendor, company, member and accountant names, and IBAN, TCKN, VKN, card, phone and e-mail patterns, are replaced by placeholders and restored in the reply. Transaction descriptions, uploaded-document text and chat questions go with only those replacements, so free text can still hold personal data that neither the patterns nor the known names catch. \u201cAs written\u201d sends everything as it is; \u201coff\u201d sends nothing.",
        },
        smtp_provider: {
          name: "E-mail provider (SMTP)",
          sends: "Recipient address, subject and body of every e-mail sent: alerts, briefings, invitations, password-reset links.",
        },
        slack_webhook: {
          name: "Slack / Teams / custom notification address (only when the company sets one)",
          sends: "The alert text, which may name a counterparty.",
        },
        whatsapp_twilio: {
          name: "WhatsApp (Meta) / Twilio (only when the company sets a number)",
          sends: "The recipient's phone number and the alert text.",
        },
        stripe: {
          name: "Stripe (billing)",
          sends: "Company name, billing contact, customer and subscription numbers.",
        },
        sso_provider: {
          name: "Sign-in with Microsoft / Google / GitHub (only when a person signs in with it)",
          sends: "The provider authenticates the person and returns their id, e-mail and name.",
        },
        sentry: {
          name: "Sentry error tracking (only when switched on at install)",
          sends: "Error events with keys scrubbed; log lines at error level may name a counterparty.",
        },
      },
    },
    aiEgress: {
      title: "Data sent to the AI provider",
      intro: "Chat, written summaries and reading uploaded documents can send text to an AI provider. Here you see to whom, in which mode, what kind of data goes, and how much went in the last 30 days. This page describes what the software does; it does not decide whether a transfer is lawful.",
      provider: "Provider and model",
      providerDefault: "the provider's default address",
      local: "On this server or network",
      outside: "Outside this server or network",
      current: "Mode in force",
      sourceOrg: "Chosen by your company's owner.",
      sourcePlatform: "The platform's setting ({mode}); your company has not chosen its own.",
      chooseTitle: "What may leave for the AI provider",
      capped: "Your earlier choice is looser than this installation allows, so the platform's mode applies.",
      useDefault: "Go back to the platform's mode",
      saved: "Saved. The choice is recorded in the decision history (who, when).",
      notAllowed: "Not available here: the platform setting (LLM_DATA_MODE) is stricter; a company can only tighten it.",
      failed: "The choice could not be saved just now. Try again in a moment.",
      categoriesTitle: "In the mode in force, this is what goes",
      documentNever: "Uploaded-document text is never sent (LLM_DOCUMENT_TEXT=never): reading falls back to the built-in readers and the upload says the AI step was skipped.",
      usageTitle: "Last {days} days",
      usage: "{calls} calls, {size} sent.",
      usageNote: "Counts only. No question, document or reply is stored for this count.",
      dictionary: "Names the masking knows from your books: {n}.",
      dictionaryTruncated: "The list was cut at its limit: names beyond it are not replaced.",
      dictionaryIncomplete: "Part of your books could not be read for this list just now: in masked mode nothing is sent until it can be.",
      refused: "{n} AI calls were not made in masked mode, so nothing was sent and you saw the result without AI text (company not known for the call: {context}; names list unreadable: {dictionary}).",
      reindexPending: "{n} document chunks have search vectors made under a different mode or key: they are left out of vector search until the maintenance job re-computes them.",
      residual: "Residual risk: free-text descriptions and documents can still hold personal data that neither the patterns nor the names in your books catch: a person named only in a note, and names that appear for the first time in a document being read (not yet in your books) go as written. Identifiers are replaced only with clear evidence (a label such as IBAN, TCKN, Tel, or an unmistakable format), so an unlabelled tax number, card number or a mobile number written without +90 or spaces goes as written. Numbers that are clearly amounts (with separators, a currency or in an amount field) and dates are never changed (tested on 200,000 lines); an 11-digit number with none of these may be taken for an ID number and masked. Replies are restored to the exact original spelling before you see them; a placeholder the model invents is shown as \"[bilinmeyen taraf]\" and never written into your books.",
      modes: {
        off: { label: "Off", hint: "Nothing is sent. Chat and written summaries are unavailable; the numbers, reports and rule-based texts keep working." },
        masked: { label: "Masked", hint: "Names the books hold and identifiers are replaced by placeholders before sending and restored in the reply. If the company or its names list is not known for a call, nothing is sent." },
        raw: { label: "As is", hint: "Everything goes exactly as written. Choose this only on purpose." },
      },
      categories: {
        figures: "Amounts, dates and currencies",
        counterparties: "Names of customers and suppliers",
        company: "Your company's name",
        identifiers: "IBAN, tax and ID numbers, cards, phones, e-mail",
        descriptions: "Transaction descriptions",
        document_text: "Text of uploaded documents",
        chat: "Questions and chat history",
        embeddings: "Document pieces for search",
      },
      states: { sent: "Sent as is", replaced: "Replaced by placeholders", partly: "Only known names and identifiers replaced", not_sent: "Not sent" },
    },
    retention: {
      title: "Retention periods",
      intro: "Accounting records (transactions, ledger, journal, open items, approvals, decisions) are never deleted automatically. The values below are in days.",
      dryRunOn: "The cleanup job currently only produces a report and deletes nothing.",
      dryRunOff: "The cleanup job is on: data past its period is deleted.",
      unit: "days",
      keep: "0 = keep",
      floor: "At least {n} days",
      platform: "Platform default",
      yours: "Your company's value",
      save: "Save",
      saving: "Saving…",
      saved: "Saved.",
      failed: "Could not save: check the values.",
      reset: "Back to the default",
      labels: {
        upload_days: "Uploaded raw file, raw text and text chunks (after processing)",
        outbox_body_days: "Sent e-mail bodies (after delivery; recipient and status stay)",
        notification_days: "In-app notifications",
        alert_history_days: "Alert history",
        token_days: "Expired links and invitations",
        audit_ip_days: "IP address (truncated) and browser string in the audit log",
      },
    },
  },
  degisim: {
    title: "What changed since last week",
    subtitle: "This week's picture beside the one you were shown last week. A difference does not always mean the business changed: it can come from newly uploaded data. Each row separates the two, and says \"cannot be told apart\" where it cannot. No judgement is made.",
    noPrevious: "There is no saved picture for last week.",
    compared: "Compared with the picture of {date} ({days} days ago)",
    showRecords: "Show records ({n})",
    hideRecords: "Hide records ({n})",
    moreRecords: "… and {n} more records",
    openList: "Open the list",
    total: "Total",
    none: "none",
    missingThen: "Not in last picture",
    missingNow: "Not there now",
    noName: "Unnamed record",
    originWorld: "Happened during the week",
    originNewData: "Comes from newly uploaded data",
    originUndetermined: "Cannot be told apart",
    originCountWorld: "{n} happened during the week",
    originCountNewData: "{n} come from newly uploaded data",
    originCountUndetermined: "{n} cannot be told apart",
    balanceTitle: "Bank balance ({currency})",
    balanceThen: "Last week: {amount} (statement of {date})",
    balanceNow: "Now: {amount} (statement of {date})",
    balanceDiff: "Difference: {amount}",
    balanceFromStatement: "This difference comes from a newly uploaded statement.",
    balanceUndetermined: "Where this difference comes from cannot be told apart.",
    balanceStale: "This week's statement is {n} days old; the comparison is not current.",
    collectedTitle: "Collected",
    collectedSummary: "{count} receivables that were open last week are now settled: {amount}",
    withPromise: "{n} of them had a promised date",
    overdueTitle: "Newly overdue",
    overdueReceivables: "Receivables: {count} items, {amount}",
    overduePayables: "Payments: {count} items, {amount}",
    promisesTitle: "Promises",
    promisesKept: "Paid on or before the promised date: {count}",
    promisesPassed: "Promised date passed, no payment by then: {count}",
    promisesNew: "New promises recorded this week: {count}",
    promisesNote: "Two dates side by side; neither is presented as the reason for the other.",
    paidTitle: "Payables paid",
    paidSummary: "{count} payables that were open last week are now settled: {amount}",
    enteredTitle: "Obligations that entered the next 14 days",
    enteredSummary: "{count} items, {amount}",
    enteredWorld: "It was further out in last week's picture; the date came closer.",
    newDataTitle: "New data",
    newDataFiles: "{n} files uploaded",
    newDataRows: "{n} rows added",
    newDataWaiting: "{n} records wait for your decision ({fresh} arrived this week)",
    newDataWaitingLink: "Records waiting",
    newDataNote: "If a difference above comes from these files, its own row says \"comes from newly uploaded data\".",
    decisionsTitle: "Decisions taken",
    decisionsSummary: "{n} decisions were recorded by people this week.",
    decisionsLink: "Open the decision history",
    dueOn: "Due: {date}",
    promisedOn: "Promised date: {date}",
    paidOn: "Payment date: {date}",
    daysOverdue: "{n} days past due",
    stillOpen: "The receivable is still open",
    rowsAdded: "{n} rows added",
    instrumentTax: "Tax",
    instrumentCheque: "Cheque",
    instrumentNote: "Promissory note",
    instrumentRecurring: "Recurring payment",
    fileStatus: "Status: {status}",
    nothingListed: "There is no difference to list between the two pictures.",
    onDate: "Date: {date}",
    failed: "The comparison with last week could not be loaded",
  },
  customers: {
    title: "Customer card",
    listTitle: "Customers",
    listSubtitle: "The customers who owe you. Figures are facts measured from your records; there is no score, rating, label or ranking.",
    loading: "Loading…",
    failed: "The customer information could not be loaded",
    retry: "Try again",
    notFound: "This customer was not found.",
    backToList: "Back to the customers list",
    searchLabel: "Search by customer name",
    searchPlaceholder: "Type a name",
    sortLabel: "Sort by",
    sortName: "Name",
    sortOverdue: "Oldest overdue",
    sortPromise: "Last promise",
    sortReminder: "Last reminder",
    sortAsc: "Ascending",
    sortDesc: "Descending",
    sortNote: "There is no sort by amount: amounts are in different currencies and are never added together.",
    colName: "Customer",
    colOpen: "Open receivables",
    colOverdue: "Oldest overdue",
    colPromise: "Last promise",
    colReminder: "Last reminder prepared",
    noOpen: "No open receivables",
    noOverdue: "None past due",
    noPromise: "No promise recorded",
    noReminder: "None prepared",
    openCount: "{n} items",
    daysLate: "{n} days",
    promiseLine: "Promise for {date} · recorded {on}",
    spellingsMerged: "{n} spellings combined",
    contactHeld: "Contact details on file",
    openCard: "Open card",
    empty: "No receivable in the records names a customer.",
    noMatch: "No customer matches your search.",
    truncated: "There are so many records that only part was read; the list may be incomplete.",
    countLine: "{n} customers",
    linkTitle: "Open the customer card of {name}",
    sectionSpellings: "Spellings combined on this card",
    spellingsNote: "Names that differ only in case, punctuation or the company-type ending (A.Ş., Ltd. Şti.), or that carry the same tax number, count as one customer. Each row shows the name its record was written under.",
    spellingCount: "{name} ({n} records)",
    writtenAs: "Name on the record: {name}",
    sectionOpen: "Open receivables",
    openEmpty: "This customer has no open receivables.",
    totalsNote: "Totals are per currency; they are never added together.",
    totalLine: "{amount} ({n} items)",
    document: "Invoice no {no}",
    noDocument: "invoice number not on record",
    due: "Due: {date}",
    noDue: "due date not on record",
    overdueDays: "{n} days overdue",
    remainingDays: "{n} days left",
    dueToday: "due today",
    issued: "Issued: {date}",
    partlyPaid: "amount is what is still unpaid; total {total}, paid {paid}",
    source: "Source: {file} (uploaded {date})",
    noSource: "Source file not on record",
    noSourceNote: "The source file of {n} rows is not on record.",
    sourceNote: "The row number inside the file is not stored; the file name and the day it was uploaded are shown as the source.",
    rowsTruncated: "There are many records; only the first {n} rows are shown.",
    sectionCollected: "Collected in the last 12 months",
    collectedNote: "The payment day is the date of the last confirmed bank match that closed the receivable (the day the money moved at the bank).",
    collectedEmpty: "No receivable of this customer was closed in the last 12 months.",
    paidOn: "Paid on: {date}",
    onTimeBy: "on the due day or {n} days before",
    onTimeSame: "on the due day",
    lateBy: "{n} days late",
    noDelay: "no due date, so no delay was worked out",
    bankLine: "Bank line: {date}",
    bankFile: "Bank file: {file}",
    sectionBehaviour: "Measured payment behaviour",
    behaviourPeriod: "Period: {start} – {end} (last {months} months)",
    behaviourDate: "The payment day is the date of the last confirmed bank match that closed the receivable. Proposed or rejected matches are not counted.",
    behaviourFacts: "Of the {n} receivables closed in the last {months} months, {onTime} were paid on or before the due day and {late} after it.",
    behaviourMedian: "Among the late ones the median delay is {median} days (longest {longest} days).",
    behaviourNoLate: "None was paid late.",
    behaviourTooFew: "Not enough records to measure: {n} closed receivables with a due date and a confirmed bank match in the last {months} months; at least {min} are needed.",
    behaviourSample: "Sample: {n} closed receivables",
    behaviourNoDue: "{n} closed receivables have no due date on record and were left out of the measurement.",
    behaviourNoMatch: "{n} closed receivables have no confirmed bank match; their payment day is unknown, so they were left out.",
    behaviourCaveat: "These are counts measured in the past. They do not predict a future payment, say why anything happened, and are not an assessment of the customer.",
    sectionPromises: "Promised collections",
    promisesNone: "No promised day is recorded for this customer.",
    promisesSummary: "Promises given: {given} · paid by the promised day: {kept} · paid after it: {paidAfter} · day passed, still open: {passed} · day not yet reached: {upcoming}",
    promisesNote: "A promise is your own recorded statement. Two dates are written side by side; neither is presented as the cause of the other.",
    promiseBy: "recorded by {name}",
    promiseChanged: "the promised day changed {n} times",
    promiseMatched: "matching bank payment: {date}",
    promiseWithoutDay: "{n} \"I called\" marks were made without a promised day.",
    promiseState: {
      kept: "paid on or before the promised day",
      paid_after: "paid after the promised day",
      closed_no_match: "receivable closed; no confirmed bank match",
      upcoming: "promised day not reached, receivable open",
      passed: "promised day passed, receivable still open",
    },
    sectionReminders: "Reminder drafts prepared",
    remindersEmpty: "No draft has been prepared for this customer yet.",
    remindersNote: "This list only shows that you prepared a draft; Tiphys cannot know whether the message was sent.",
    reminderLine: "{date} · {tone} · {n} items · {action}",
    openReminder: "Prepare a reminder draft",
    sectionDecisions: "Decisions about this customer",
    decisionsEmpty: "No decision is recorded about this customer.",
    decisionsNote: "Decisions on record: your marks, bank matches and payment plan changes.",
    decisionLine: "{date} · {kind} · {outcome}",
    decisionBy: "{name}",
    decisionDocument: "Invoice no {no}",
    decisionsLink: "Whole decision history",
    sectionContact: "Contact details",
    contactIntro: "Optional. Stored only if you type it; Tiphys sends nothing with these details, it only fills in the links of the reminder draft.",
    contactPrivacy: "These are personal data: write only what you need. They are part of the company data export and are deleted if your company is deleted.",
    contactEmail: "E-mail",
    contactPhone: "Phone",
    contactPerson: "Contact person",
    contactNote: "Note",
    contactPhoneHint: "Write a Turkish number like 0532 123 45 67 and any other country like +49 ...",
    contactSave: "Save",
    contactSaving: "Saving…",
    contactSaved: "Saved",
    contactDelete: "Delete the contact details",
    contactDeleteConfirm: "Yes, delete",
    contactDeleteCancel: "Cancel",
    contactDeleteAsk: "This customer's e-mail, phone, contact person and note will be deleted. Are you sure?",
    contactEdit: "Edit",
    contactNone: "No contact details are on file for this customer.",
    contactAdd: "Add contact details",
    contactStoredPhone: "Stored number: {display}. The WhatsApp link uses this address: wa.me/{digits}",
    contactChanged: "Last changed by {name}, {date}",
    contactChangedUnknown: "Last changed: {date}",
    contactOthers: "Contact details are also on file under another combined spelling; the most recently changed is shown.",
    contactReadOnly: "This role cannot change contact details or combine customers; only the owner, admin and CFO can.",
    contactFailed: "The contact details could not be saved",
    sectionSimilar: "Records under a similar name",
    similarLine: "There are records under a similar name: {names}",
    similarNote: "These are suggested only because the names look alike; the system merges none of them by itself. If you say they are one customer, the cards are combined.",
    similarOpen: "Open the card of {name}",
    similarMark: "Mark as the same customer",
    similarConfirm: "Combine {one} and {two} as one customer? Their receivables are shown together on this card and in the list; no record changes and each row keeps its own name. This is recorded as a decision and can be taken back at any time.",
    similarConfirmYes: "Yes, combine",
    similarConfirmNo: "Cancel",
    similarFailed: "The customers could not be combined",
    linksTitle: "Combined records",
    linkLine: "{a} + {b} · {on}",
    linkBy: "combined by {name}",
    unlink: "Separate",
    unlinkFailed: "The combination could not be taken back",
    decisionNote: "Recorded decision kind: combining customer names",
    needPermission: "Customer cards can be read only by the owner, admin, CFO and accountant.",
    recipientMail: "Recipient: {email} (from the customer card)",
    recipientWhatsapp: "WhatsApp number: {display} (from the customer card)",
    recipientPerson: "Contact: {name} (from the customer card)",
    recipientNone: "There is no recipient on the customer card; you choose the recipient.",
    recipientAdd: "Add contact details",
    recipientEdit: "Edit on the customer card",
    recipientNote: "These links only open your own app; Tiphys sends nothing. The recipient is filled in from the customer card; check it before you send.",
    cardOf: "Customer card of {name}",
  },
  haftalikOzet: {
    openLink: "Print / save as PDF",
    title: "Weekly summary",
    sheetTitle: "Weekly cash summary",
    subtitle: "The summary that will go on paper is below. Only this page is printed; the menu and buttons stay off it. In the browser's print window choose \"Save as PDF\" as the destination.",
    back: "Back to this week",
    printButton: "Print / save as PDF",
    pickTitle: "Include on the paper",
    pickHelp: "A section you untick stays off the paper; the paper says which sections were hidden.",
    restrictedTag: "not available: you lack access",
    company: "Company",
    week: "Week",
    weekUnknown: "Could not be read from the records",
    preparedAt: "Prepared at",
    preparedBy: "Prepared by",
    preparedByUnknown: "Unknown",
    hiddenNotice: "Sections hidden in this printout: {list}.",
    restrictedNotice: "Not in this printout because you lack access: {list}.",
    footerPartial: "Partial summary: some sections were hidden",
    footerPage: "Page",
    footerNote: "Tiphys makes this summary from the records; it contains nothing that is not in the records.",
    notRecordedReadOnly: "That this was prepared is not on record: your role cannot write records.",
    notRecordedFailed: "That this was prepared could not be put on record; the time is this computer's clock.",
    recorded: "The preparation is on record.",
    sections: {
      cash: "Cash position",
      payables: "Payable this week",
      receivables: "To collect this week",
      overdue: "Overdue receivables",
      promises: "Promised collections",
      obligations: "Obligations in the next 14 days",
      change: "Since last week",
      waiting: "Waiting for a decision",
    },
    obligationsTitle: "Obligations in the next 14 days",
    obligationsNote: "Invoices payable this week are in their own list; here are the tax calendar, cheques and notes, recurring payments and the second week's invoices. Amounts are in the company currency; other currencies are written separately under \"Not in this summary\".",
    obligationsEmpty: "No dated obligation of this kind in the next 14 days.",
    groupTax: "Tax calendar",
    groupCheque: "Cheques and notes",
    groupRecurring: "Recurring payments",
    groupInvoicesWeek2: "Second week's invoices",
    unknownsTitle: "Not in this summary, and unknowns",
    unknownsLead: "The items below are not in this summary or are not known in the records. This paper is not a complete picture.",
    staleAccount: "{account}: last statement {date}, {days} days ago",
    accountUnnamed: "Unnamed account",
    ledgerUpdating: "The ledger is being updated right now; the figures on this page may be incomplete.",
    balanceAge: "{days} days ago",
    balanceStale: "old statement",
    preparedTitle: "Prepared summaries",
    preparedEmpty: "No summary has been prepared yet.",
    preparedFailed: "The prepared summaries could not be loaded",
    preparedNote: "The record only shows that a summary was prepared; we do not know where the paper went.",
    preparedRow: "{date} · {by}",
    preparedHidden: "Hidden: {list}",
    preparedAll: "All sections were on it",
    hideNames: "Hide customer and supplier names",
    hideNamesHelp: "When on, every name on the printout is replaced by a placeholder that belongs to that printout (Customer 1, Supplier 1 ...); the same party gets the same placeholder in every section. Names inside descriptions are hidden too.",
    namesHiddenNotice: "Customer and supplier names were hidden in this printout.",
    footerPartialNames: "Partial summary: customer and supplier names were hidden",
    footerPartialBoth: "Partial summary: some sections and customer and supplier names were hidden",
    preparedNamesHidden: "Customer and supplier names were hidden",
    maskCustomer: "Customer {n}",
    maskSupplier: "Supplier {n}",
    maskPayee: "Payee {n}",
    maskParty: "Party {n}",
    loading: "Loading…",
  },
};
