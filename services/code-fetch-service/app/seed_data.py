SAMPLE_ABAP_OBJECTS = [
    {
        "object_name": "Z_LEGACY_REPORT",
        "object_type": "REPORT",
        "source_code": """REPORT z_legacy_report.

DATA: lv_matnr TYPE matnr,
      lt_mara  TYPE TABLE OF mara,
      lt_marc  TYPE TABLE OF marc.

START-OF-SELECTION.
  PERFORM fetch_material_data.
  PERFORM display_results.

FORM fetch_material_data.
  SELECT * FROM mara INTO TABLE lt_mara
    WHERE mtart = 'FERT'.

  LOOP AT lt_mara INTO DATA(ls_mara).
    SELECT * FROM marc INTO TABLE lt_marc
      WHERE matnr = ls_mara-matnr.
  ENDLOOP.
ENDFORM.

FORM display_results.
  LOOP AT lt_mara INTO DATA(ls_mara).
    WRITE: / ls_mara-matnr, ls_mara-mbrsh.
  ENDLOOP.
  MESSAGE 'Processing complete' TYPE 'I'.
ENDFORM."""
    },
    {
        "object_name": "ZCL_LEGACY_PROCESSOR",
        "object_type": "CLASS",
        "source_code": """CLASS zcl_legacy_processor DEFINITION
  PUBLIC FINAL CREATE PUBLIC.

  PUBLIC SECTION.
    METHODS:
      constructor,
      process_order
        IMPORTING iv_order_id TYPE vbeln,
      send_notification
        IMPORTING iv_message TYPE string.

  PRIVATE SECTION.
    DATA: mv_status TYPE string.
ENDCLASS.

CLASS zcl_legacy_processor IMPLEMENTATION.
  METHOD constructor.
    MOVE 'INITIALIZED' TO mv_status.
  ENDMETHOD.

  METHOD process_order.
    DATA: lv_vbak TYPE vbak.
    SELECT * FROM vbak INTO lv_vbak
      WHERE vbeln = iv_order_id.

    IF sy-subrc = 0.
      CALL FUNCTION 'Z_PROCESS_SALES_ORDER'
        IN BACKGROUND TASK
        EXPORTING iv_vbeln = iv_order_id.
      MOVE 'PROCESSED' TO mv_status.
    ELSE.
      MESSAGE 'Order not found' TYPE 'E'.
    ENDIF.
  ENDMETHOD.

  METHOD send_notification.
    CALL FUNCTION 'Z_SEND_EMAIL'
      IN BACKGROUND TASK
      EXPORTING iv_message = iv_message.
  ENDMETHOD.
ENDCLASS."""
    },
    {
        "object_name": "Z_UTILITY_FM",
        "object_type": "FUNCTION_MODULE",
        "source_code": """FUNCTION z_utility_fm.
*"  IMPORTING
*"     VALUE(IV_BUKRS) TYPE  BUKRS
*"     VALUE(IV_GJAHR) TYPE  GJAHR
*"  EXPORTING
*"     VALUE(EV_BALANCE) TYPE  WRBTR

  DATA: lt_bkpf TYPE TABLE OF bkpf,
        lv_sum  TYPE wrbtr.

  FIELD-SYMBOLS: <fs_bkpf> TYPE bkpf.

  SELECT * FROM bkpf INTO TABLE lt_bkpf
    WHERE bukrs = iv_bukrs
    AND   gjahr = iv_gjahr.

  LOOP AT lt_bkpf ASSIGNING <fs_bkpf>.
    ADD <fs_bkpf>-dmbtr TO lv_sum.
  ENDLOOP.

  MOVE lv_sum TO ev_balance.

ENDFUNCTION."""
    },
    {
        "object_name": "Z_DATA_MIGRATOR",
        "object_type": "REPORT",
        "source_code": """REPORT z_data_migrator.

DATA: lt_ekko  TYPE TABLE OF ekko,
      lt_ekpo  TYPE TABLE OF ekpo,
      lv_count TYPE i.

PARAMETERS: p_bukrs TYPE bukrs OBLIGATORY.

START-OF-SELECTION.
  SELECT * FROM ekko INTO TABLE lt_ekko
    WHERE bukrs = p_bukrs.

  LOOP AT lt_ekko INTO DATA(ls_ekko).
    SELECT * FROM ekpo INTO TABLE lt_ekpo
      WHERE ebeln = ls_ekko-ebeln.
    ADD 1 TO lv_count.
  ENDLOOP.

  WRITE: / 'Total PO records migrated:', lv_count.
  MESSAGE 'Migration complete' TYPE 'I'."""
    }
]
