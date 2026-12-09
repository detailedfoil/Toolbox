// Fictional trade-counter screens. Each entry is placed on a fixed character grid.
typedef struct {
    int col, row;
    const wchar_t *text;
    D colour;
} Line;

typedef struct {
    int left, top, right, bottom;
    int doubleLine;
} WindowBox;

typedef struct {
    const wchar_t *name;
    const Line *lines;
    WindowBox boxes[2];
    int boxCount;
    const Line *contents[2];
} Screen;

#define T(x,y,s) {x,y,L##s,0}
#define C(x,y,s,c) {x,y,L##s,c}
#define END {0,0,0,0}

static const Line menu[] = {
    T(2,1,"BRANCH SUPPLIES"), T(2,3,"MAIN MENU"),
    T(4,6,"1.  STOCK ENQUIRY"), T(4,8,"2.  PRODUCT ENQUIRY"),
    T(4,10,"3.  SALES ORDER"), T(4,12,"4.  ORDER DETAILS"),
    T(4,14,"5.  BRANCH STOCK"), END
};
static const Line enquiry[] = {
    T(2,1,"STOCK ENQUIRY"), T(2,3,"BRANCH REFERENCE     LB-014"),
    T(2,5,"CODE"), T(19,5,"DESCRIPTION"), T(58,5,"STOCK"), T(69,5,"PRICE"),
    T(2,7,"DR-0110"), T(19,7,"DRAINAGE PIPE"), T(60,7,"128"), T(69,7,"£18.40"),
    T(2,8,"BN-0045"), T(19,8,"PLASTIC BEND"), T(61,8,"34"), T(70,8,"£4.95"),
    T(2,9,"LN-1800"), T(19,9,"CONCRETE LINTEL"), T(62,9,"9"), T(69,9,"£37.50"),
    T(2,10,"GR-0250"), T(19,10,"CHANNEL GRATE"), T(61,10,"54"), T(69,10,"£12.08"),
    END
};
static const Line order[] = {
    T(2,1,"SALES ORDER"), T(2,3,"ORDER REFERENCE     SO-000146"), T(50,3,"DATE     08/12/26"),
    T(2,4,"CUSTOMER            TEST ACCOUNT"), T(50,4,"DEPOT    LB-014"),
    T(2,6,"CODE"), T(15,6,"DESCRIPTION"), T(45,6,"QTY"), T(52,6,"UNIT"), T(61,6,"NET"), T(70,6,"VAT"),
    T(2,8,"DR-0110"), T(15,8,"110MM PVC DRAINAGE PIPE"), T(45,8,"004"), T(52,8,"18.40"), T(61,8,"73.60"), T(70,8,"14.72"),
    T(2,9,"CO-011O"), T(15,9,"FLEXIBLE COUPLING"), T(45,9,"002"), T(53,9,"6.05"), T(61,9,"12.10"), T(71,9,"2.42"),
    T(2,10,"BN-0045"), T(15,10,"45° PLASTIC BEND"), T(45,10,"001"), T(53,10,"4.95"), T(62,10,"4.95"), T(71,10,"0.99"),
    T(2,11,"CR-I01L"), T(15,11,"DELIVERY CREDIT"), T(44,11,"-001"), T(52,11,"10.00"), T(60,11,"-10.00"), T(70,11,"-2.00"),
    T(51,14,"NET TOTAL"), T(68,14,"£80.65"),
    T(51,15,"VAT"), T(68,15,"£16.13"),
    T(51,17,"ORDER TOTAL"), T(68,17,"£96.78"), END
};
static const Line quantity[] = {
    T(17,7,"CHANGE QUANTITY"), T(17,9,"ORDER REFERENCE"), T(48,9,"DR-0110"),
    T(17,10,"AVAILABLE STOCK"), T(48,10,"00128"),
    T(17,12,"STOCK QUANTITY"), T(48,12,"00004"),
    T(17,15,"ENTER  SAVE     ESC  CANCEL"), END
};
static const Line confirm[] = {
    T(27,10,"CONFIRM STOCK TRANSFER"), T(27,12,"MOVE 00004 TO DEPOT LB-015?"),
    T(27,14,"ENTER YES     ESC NO"), END
};
static const Line ledger[] = {
    T(1,0,"STOCK ENQUIRY / BIN AVAILABILITY"),
    T(1,2,"CODE        DESCRIPTION                      BIN     FREE ON ORD ALLOC PRICE"),
    T(1,3,"----------------------------------------------------------------------------"),
    T(1,4,"IV-0O01     UNDERGROUND DRAINAGE PIPE        A-01      024    036   006 18.40"),
    T(1,5,"IV-O001     UNDERGROUND DRAINAGE PIPE        A-02      002    000   002 18.04"),
    T(1,6,"1L-I1IL     45° PVC BEND 110MM               B-11      000    240   120  4.95"),
    T(1,7,"1L-I11L     87.5° PVC BEND 110MM             B-12      006    000   004  4.59"),
    T(1,8,"S5-55S5     150×150 GRATE & FRAME            C-10      001    012   000 12.08"),
    T(1,9,"S5-S555     225×225 GRATE & FRAME            C-11      054    018   022 21.80"),
    T(1,10,"B8-B8B8     CONCRETE LINTEL 100×65×1800      Y-04     -001    008   001 37.50"),
    T(1,11,"F6-G6B8     ½″ BRASS ADAPTOR BSP              E-02      017    000   001  3.05"),
    T(1,12,"Z2-2Z2Z     M12 × 1.75 GALVANISED BOLT        H-01      005    999   100  0.08"),
    T(1,13,"001128      TWIN WALL PIPE 6M [CLASS SN8]     Y-06      004    042   003 95.99"),
    T(1,14,"000128      TWIN WALL PIPE 3M [CLASS SN8]     Y-07      040    000   000 59.99"),
    T(1,15,"WH-771      REPLACEMENT SEAL (OLD STOCK)     RET       008    000   000  0.09"),
    T(1,16,"----------------------------------------------------------------------------"),
    T(1,18,"TOTAL ITEMS: 012                      STOCK VALUE: £1,287.09"), END
};
static const Line alerts[] = {
    T(2,1,"BRANCH STOCK"), T(2,3,"CODE"), T(22,3,"DESCRIPTION"), T(58,3,"STOCK"), T(69,3,"PRICE"),
    T(2,5,"XX-0000"), T(22,5,"CHANNEL GRATE"), T(59,5,"0000"), T(68,5,"£012.08"),
    C(2,6,"XX-00O0",0x427aff), C(22,6,"PLASTIC BEND",0x427aff), C(59,6,"0010",0x427aff), C(68,6,"£009.85",0x427aff),
    C(2,7,"XX-O000",0x53eafd), C(22,7,"CONCRETE LINTEL",0x53eafd), C(59,7,"-001",0x53eafd), C(68,7,"£037.50",0x53eafd),
    T(2,9,"ORDER REFERENCE   A0-00I1"), T(2,11,"F2  CHANGE QUANTITY   F6  CHECK ALLOCATION"),
    C(2,14,"WARNING: 0010 REQUESTED / 0000 AVAILABLE",0x427aff),
    C(2,15,"VAT CODE S20   −£0.05 CREDIT   RÉSERVÉ",0x53eafd), END
};
static const Line stress[] = {
    T(1,0,"WAREHOUSE ORDER EXCEPTION REPORT / END-OF-DAY RECONCILIATION"),
    T(1,2,"REF           ITEM / EXCEPTION                               QTY       DELTA"),
    T(1,3,"-----------------------------------------------------------------------------"),
    T(1,4,"SO-000120     PVC→PE ADAPTOR 110×90MM                        0001      +0.15"),
    T(1,5,"SO-000121     PACK OF ¼″ SEALS – RÉSERVÉ                      0048      −0.01"),
    T(1,6,"SO-00O121     O0O0O0 / 1Il|1I / S5S5S5 / B8B8B8              0000       0.00"),
    C(1,7,"SO-000122     BIN A-00→Y-01 / PART-CONSIGNMENT                0004     £10.08",0x225025),
    T(1,9,"     │ STOCK HOLD  │  NO RELEASE EXCEPT BY DUTY MANAGER"),
    T(1,10,"     │ RECEIPT     │  SIX DIGITS, INCLUDING LEADING ZEROES"),
    T(1,12,"F1 HELP │ F3 SAVE │ F5 STOCK │ F6 ALLOC │ F7 UP │ F8 DOWN │ F9 PRINT"),
    T(1,15,"████  POSTING FAILED  ████      RETRY 00003 / 00120"), END
};

static const Line exception[] = {
    C(50,12,"OVERRIDE DENIED",0x427aff),
    T(50,14,"REF  O0-I1-0088"),
    T(50,15,"DELTA −£0.01"),
    T(50,17,"STATUS █░▒▓    F9  EXIT"), END
};

static const Screen screens[] = {
    {L"Main menu",menu,{{0}},0,{0}},
    {L"Stock enquiry",enquiry,{{0}},0,{0}},
    {L"Sales order",order,{{0}},0,{0}},
    {L"Quantity pop-up",enquiry,{{14,5,67,17,0}},1,{quantity}},
    {L"Nested confirmation",enquiry,{{14,5,67,17,0},{24,8,60,16,1}},2,{quantity,confirm}},
    {L"Dense stock ledger",ledger,{{0}},0,{0}},
    {L"Coloured warnings",alerts,{{0}},0,{0}},
    {L"Small print and text graphics",stress,{{48,10,77,19,1}},1,{exception}},
};
#define SCREEN_COUNT ((int)(sizeof screens / sizeof screens[0]))
